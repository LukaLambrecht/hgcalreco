// HGCalLayerClusterDumper
// Dump HGCAL LayerClusters into a flat TTree (one entry per event, one vector element per LayerCluster),
// together with their layer (from the geometry, via hgcal::RecHitTools) and the indices of the
// TICL objects they end up in: CLUE3D Trackster, recovery Trackster, linked Trackster and TICLCandidate.
// The Tracksters (one TTree per collection: CLUE3D, recovery and linked) and the TICLCandidates themselves
// are written to more flat TTrees (with their energy, barycenter and the index of the object they are merged into),
// so the full chain LayerCluster -> Trackster -> linked Trackster -> TICLCandidate can be followed.
// All indices are indices in the corresponding input collection, i.e. rows in the corresponding output TTree.
// Equivalent of the HGCalRecHitDumper (see ../../RecHitDumper), but for LayerClusters.
// See ../README.md for usage and the output format.

#include <cmath>
#include <limits>
#include <string>
#include <vector>

#include "FWCore/Framework/interface/one/EDAnalyzer.h"
#include "FWCore/Framework/interface/Event.h"
#include "FWCore/Framework/interface/EventSetup.h"
#include "FWCore/Framework/interface/MakerMacros.h"
#include "FWCore/ParameterSet/interface/ParameterSet.h"
#include "FWCore/ParameterSet/interface/ConfigurationDescriptions.h"
#include "FWCore/ParameterSet/interface/ParameterSetDescription.h"
#include "FWCore/ServiceRegistry/interface/Service.h"
#include "FWCore/Utilities/interface/InputTag.h"
#include "FWCore/Utilities/interface/Exception.h"
#include "CommonTools/UtilAlgos/interface/TFileService.h"

#include "DataFormats/DetId/interface/DetId.h"
#include "DataFormats/CaloRecHit/interface/CaloCluster.h"
#include "DataFormats/HGCalReco/interface/Trackster.h"
#include "DataFormats/HGCalReco/interface/TICLCandidate.h"
#include "Geometry/CaloGeometry/interface/CaloGeometry.h"
#include "Geometry/Records/interface/CaloGeometryRecord.h"
#include "RecoLocalCalo/HGCalRecAlgos/interface/RecHitTools.h"

#include "TTree.h"

namespace {
  // output TTree for one Trackster collection (one entry per event, one vector element per Trackster)
  struct TracksterTree {
    TTree* tree = nullptr;
    bool withLinkedIndex = true;  // false for the linked Tracksters themselves
    std::vector<int> index, nlcs, linkedIndex, candidateIndex;
    std::vector<float> energy, x, y, z, axisX, axisY, axisZ, sigma;

    void book(TFileService& fs,
              const char* name,
              const char* title,
              bool withLinked,
              unsigned int* run,
              unsigned int* lumi,
              unsigned long long* event) {
      withLinkedIndex = withLinked;
      tree = fs.make<TTree>(name, title);
      tree->Branch("run", run);
      tree->Branch("lumi", lumi);
      tree->Branch("event", event);
      tree->Branch("index", &index);
      tree->Branch("raw_energy", &energy);
      tree->Branch("x", &x);
      tree->Branch("y", &y);
      tree->Branch("z", &z);
      tree->Branch("axis_x", &axisX);
      tree->Branch("axis_y", &axisY);
      tree->Branch("axis_z", &axisZ);
      tree->Branch("sigma_pca", &sigma);
      tree->Branch("nlcs", &nlcs);
      if (withLinkedIndex)
        tree->Branch("linked_index", &linkedIndex);
      tree->Branch("candidate_index", &candidateIndex);
    }

    void clear() {
      for (auto* v : {&index, &nlcs, &linkedIndex, &candidateIndex}) v->clear();
      for (auto* v : {&energy, &x, &y, &z, &axisX, &axisY, &axisZ, &sigma}) v->clear();
    }

    // fill the Tracksters of a collection, given the index of the linked Trackster each one ends up in
    // (for the linked Tracksters: the identity) and the TICLCandidate each linked Trackster ends up in
    void fill(std::vector<ticl::Trackster> const& collection,
              std::vector<int> const& toLinked,
              std::vector<int> const& linkedToCandidate) {
      for (size_t tsIdx = 0; tsIdx < collection.size(); ++tsIdx) {
        auto const& ts = collection[tsIdx];
        index.push_back(tsIdx);
        energy.push_back(ts.raw_energy());
        x.push_back(ts.barycenter().x());
        y.push_back(ts.barycenter().y());
        z.push_back(ts.barycenter().z());
        // principal axis of the Trackster (PCA), and the spread along it
        axisX.push_back(ts.eigenvectors(0).x());
        axisY.push_back(ts.eigenvectors(0).y());
        axisZ.push_back(ts.eigenvectors(0).z());
        sigma.push_back(ts.sigmasPCA()[0]);
        nlcs.push_back(ts.vertices().size());
        linkedIndex.push_back(toLinked[tsIdx]);
        candidateIndex.push_back(toLinked[tsIdx] >= 0 ? linkedToCandidate[toLinked[tsIdx]] : -1);
      }
      tree->Fill();
    }
  };

  // map each LayerCluster to a Trackster of a collection (first Trackster it belongs to, and the number of them)
  void mapLayerClusters(std::vector<ticl::Trackster> const& tracksters,
                        std::vector<int>& lcToTrackster,
                        std::vector<int>& lcNTracksters) {
    for (size_t tsIdx = 0; tsIdx < tracksters.size(); ++tsIdx) {
      for (auto lcIdx : tracksters[tsIdx].vertices()) {
        if (lcIdx >= lcToTrackster.size())
          throw cms::Exception("HGCalLayerClusterDumper") << "Trackster vertex index out of range";
        if (lcToTrackster[lcIdx] < 0)
          lcToTrackster[lcIdx] = tsIdx;
        lcNTracksters[lcIdx] += 1;
      }
    }
  }
}  // namespace

class HGCalLayerClusterDumper : public edm::one::EDAnalyzer<edm::one::SharedResources> {
public:
  explicit HGCalLayerClusterDumper(const edm::ParameterSet&);
  static void fillDescriptions(edm::ConfigurationDescriptions& descriptions);

private:
  void beginJob() override;
  void analyze(const edm::Event&, const edm::EventSetup&) override;
  void clear();

  // input tokens
  edm::EDGetTokenT<std::vector<reco::CaloCluster>> lcToken_;
  edm::EDGetTokenT<std::vector<ticl::Trackster>> tracksterToken_;
  edm::EDGetTokenT<std::vector<ticl::Trackster>> recoveryToken_;
  edm::EDGetTokenT<std::vector<ticl::Trackster>> linkedToken_;
  edm::EDGetTokenT<std::vector<std::vector<unsigned int>>> linkedToInputToken_;
  edm::EDGetTokenT<std::vector<TICLCandidate>> candidateToken_;
  edm::EDGetTokenT<std::vector<std::vector<unsigned int>>> candidateToLinkedToken_;
  edm::ESGetToken<CaloGeometry, CaloGeometryRecord> geomToken_;

  // settings
  std::string selection_;  // "all" or "tracksters"
  double minEnergy_;

  hgcal::RecHitTools rhtools_;

  // output: LayerClusters
  TTree* tree_ = nullptr;
  unsigned int run_, lumi_;
  unsigned long long event_;
  std::vector<float> x_, y_, z_, energy_;
  std::vector<int> layer_, zside_, detector_, nhits_, lcIndex_, tracksterIndex_, ntracksters_;
  std::vector<int> recoveryIndex_, linkedIndex_, nlinked_, candidateIndex_;

  // output: Tracksters (one TTree per collection)
  TracksterTree clue3dTree_, recoveryTree_, linkedTree_;

  // output: TICLCandidates
  TTree* candTree_ = nullptr;
  std::vector<int> candIndex_, candPdgId_, candCharge_, candNLinked_, candHasTrack_;
  std::vector<float> candEnergy_, candRawEnergy_, candEta_, candPhi_, candX_, candY_, candZ_;
};

HGCalLayerClusterDumper::HGCalLayerClusterDumper(const edm::ParameterSet& ps)
    : lcToken_(consumes<std::vector<reco::CaloCluster>>(ps.getParameter<edm::InputTag>("layerclusters"))),
      tracksterToken_(consumes<std::vector<ticl::Trackster>>(ps.getParameter<edm::InputTag>("tracksters"))),
      recoveryToken_(consumes<std::vector<ticl::Trackster>>(ps.getParameter<edm::InputTag>("recoveryTracksters"))),
      linkedToken_(consumes<std::vector<ticl::Trackster>>(ps.getParameter<edm::InputTag>("linkedTracksters"))),
      linkedToInputToken_(consumes<std::vector<std::vector<unsigned int>>>(
          ps.getParameter<edm::InputTag>("linkedTrackstersToInput"))),
      candidateToken_(consumes<std::vector<TICLCandidate>>(ps.getParameter<edm::InputTag>("candidates"))),
      candidateToLinkedToken_(consumes<std::vector<std::vector<unsigned int>>>(
          ps.getParameter<edm::InputTag>("candidatesToLinkedTracksters"))),
      geomToken_(esConsumes<CaloGeometry, CaloGeometryRecord>()),
      selection_(ps.getParameter<std::string>("selection")),
      minEnergy_(ps.getParameter<double>("minEnergy")) {
  if (selection_ != "all" && selection_ != "tracksters") {
    throw cms::Exception("Configuration") << "HGCalLayerClusterDumper: unknown selection '" << selection_
                                          << "' (allowed: all, tracksters)";
  }
  usesResource("TFileService");
}

void HGCalLayerClusterDumper::beginJob() {
  edm::Service<TFileService> fs;
  tree_ = fs->make<TTree>("layerclusters", "HGCAL LayerClusters");
  tree_->Branch("run", &run_);
  tree_->Branch("lumi", &lumi_);
  tree_->Branch("event", &event_);
  tree_->Branch("x", &x_);
  tree_->Branch("y", &y_);
  tree_->Branch("z", &z_);
  tree_->Branch("energy", &energy_);
  tree_->Branch("layer", &layer_);
  tree_->Branch("zside", &zside_);
  tree_->Branch("detector", &detector_);
  tree_->Branch("nhits", &nhits_);
  tree_->Branch("lc_index", &lcIndex_);
  tree_->Branch("trackster_index", &tracksterIndex_);
  tree_->Branch("ntracksters", &ntracksters_);
  tree_->Branch("recovery_index", &recoveryIndex_);
  tree_->Branch("linked_index", &linkedIndex_);
  tree_->Branch("nlinked", &nlinked_);
  tree_->Branch("candidate_index", &candidateIndex_);

  clue3dTree_.book(*fs, "clue3d_tracksters", "CLUE3D Tracksters", true, &run_, &lumi_, &event_);
  recoveryTree_.book(*fs, "recovery_tracksters", "Recovery Tracksters", true, &run_, &lumi_, &event_);
  linkedTree_.book(*fs, "linked_tracksters", "Linked Tracksters", false, &run_, &lumi_, &event_);

  candTree_ = fs->make<TTree>("candidates", "TICLCandidates");
  candTree_->Branch("run", &run_);
  candTree_->Branch("lumi", &lumi_);
  candTree_->Branch("event", &event_);
  candTree_->Branch("index", &candIndex_);
  candTree_->Branch("energy", &candEnergy_);
  candTree_->Branch("raw_energy", &candRawEnergy_);
  candTree_->Branch("eta", &candEta_);
  candTree_->Branch("phi", &candPhi_);
  candTree_->Branch("pdgid", &candPdgId_);
  candTree_->Branch("charge", &candCharge_);
  candTree_->Branch("has_track", &candHasTrack_);
  candTree_->Branch("nlinked", &candNLinked_);
  candTree_->Branch("x", &candX_);
  candTree_->Branch("y", &candY_);
  candTree_->Branch("z", &candZ_);
}

void HGCalLayerClusterDumper::clear() {
  for (auto* v : {&x_, &y_, &z_, &energy_}) v->clear();
  for (auto* v : {&layer_, &zside_, &detector_, &nhits_, &lcIndex_, &tracksterIndex_, &ntracksters_,
                  &recoveryIndex_, &linkedIndex_, &nlinked_, &candidateIndex_}) v->clear();
  for (auto* t : {&clue3dTree_, &recoveryTree_, &linkedTree_}) t->clear();
  for (auto* v : {&candIndex_, &candPdgId_, &candCharge_, &candNLinked_, &candHasTrack_}) v->clear();
  for (auto* v : {&candEnergy_, &candRawEnergy_, &candEta_, &candPhi_, &candX_, &candY_, &candZ_}) v->clear();
}

void HGCalLayerClusterDumper::analyze(const edm::Event& event, const edm::EventSetup& setup) {
  clear();
  run_ = event.id().run();
  lumi_ = event.id().luminosityBlock();
  event_ = event.id().event();
  rhtools_.setGeometry(setup.getData(geomToken_));

  auto const& layerclusters = event.get(lcToken_);
  auto const& tracksters = event.get(tracksterToken_);
  auto const& recovery = event.get(recoveryToken_);
  auto const& linked = event.get(linkedToken_);
  auto const& linkedToInput = event.get(linkedToInputToken_);
  auto const& candidates = event.get(candidateToken_);
  auto const& candidateToLinked = event.get(candidateToLinkedToken_);
  const size_t nLCs = layerclusters.size();

  // map each LayerCluster to the Tracksters of each collection
  // note: a LayerCluster can be shared between Tracksters; the first one is kept,
  //       and the number of Tracksters it belongs to is stored separately.
  std::vector<int> lcToTrackster(nLCs, -1), lcNTracksters(nLCs, 0);
  std::vector<int> lcToRecovery(nLCs, -1), lcNRecovery(nLCs, 0);
  std::vector<int> lcToLinked(nLCs, -1), lcNLinked(nLCs, 0);
  mapLayerClusters(tracksters, lcToTrackster, lcNTracksters);
  mapLayerClusters(recovery, lcToRecovery, lcNRecovery);
  mapLayerClusters(linked, lcToLinked, lcNLinked);

  // map the input Tracksters of the linking to the linked Tracksters
  // note: the input indices run over the CLUE3D Tracksters first, then the recovery Tracksters
  //       (the order of tracksters_collections in ticlTracksterLinks).
  std::vector<int> clue3dToLinked(tracksters.size(), -1), recoveryToLinked(recovery.size(), -1);
  for (size_t linkedIdx = 0; linkedIdx < linkedToInput.size(); ++linkedIdx) {
    for (auto inputIdx : linkedToInput[linkedIdx]) {
      if (inputIdx < tracksters.size())
        clue3dToLinked[inputIdx] = linkedIdx;
      else if (inputIdx - tracksters.size() < recovery.size())
        recoveryToLinked[inputIdx - tracksters.size()] = linkedIdx;
      else
        throw cms::Exception("HGCalLayerClusterDumper") << "linking input index out of range";
    }
  }

  // map the linked Tracksters to the TICLCandidates
  std::vector<int> linkedToCandidate(linked.size(), -1);
  for (size_t candIdx = 0; candIdx < candidateToLinked.size(); ++candIdx) {
    for (auto linkedIdx : candidateToLinked[candIdx]) {
      if (linkedIdx >= linked.size())
        throw cms::Exception("HGCalLayerClusterDumper") << "candidate linked Trackster index out of range";
      if (linkedToCandidate[linkedIdx] < 0)
        linkedToCandidate[linkedIdx] = candIdx;
    }
  }

  // loop over LayerClusters
  for (size_t lcIdx = 0; lcIdx < nLCs; ++lcIdx) {
    auto const& lc = layerclusters[lcIdx];
    if (lc.energy() < minEnergy_)
      continue;
    if (selection_ == "tracksters" && lcToTrackster[lcIdx] < 0)
      continue;
    auto const& hits = lc.hitsAndFractions();
    if (hits.empty())
      continue;
    // note: all hits of a LayerCluster are in the same layer, so the first one is used for the layer info
    const DetId id = hits[0].first;
    x_.push_back(lc.position().x());
    y_.push_back(lc.position().y());
    z_.push_back(lc.position().z());
    energy_.push_back(lc.energy());
    layer_.push_back(rhtools_.getLayerWithOffset(id));
    zside_.push_back(rhtools_.zside(id));
    detector_.push_back(id.det());
    nhits_.push_back(hits.size());
    lcIndex_.push_back(lcIdx);
    tracksterIndex_.push_back(lcToTrackster[lcIdx]);
    ntracksters_.push_back(lcNTracksters[lcIdx]);
    recoveryIndex_.push_back(lcToRecovery[lcIdx]);
    linkedIndex_.push_back(lcToLinked[lcIdx]);
    nlinked_.push_back(lcNLinked[lcIdx]);
    candidateIndex_.push_back(lcToLinked[lcIdx] >= 0 ? linkedToCandidate[lcToLinked[lcIdx]] : -1);
  }
  tree_->Fill();

  // loop over Tracksters (one TTree per collection)
  std::vector<int> linkedToLinked(linked.size());
  for (size_t linkedIdx = 0; linkedIdx < linked.size(); ++linkedIdx)
    linkedToLinked[linkedIdx] = linkedIdx;
  clue3dTree_.fill(tracksters, clue3dToLinked, linkedToCandidate);
  recoveryTree_.fill(recovery, recoveryToLinked, linkedToCandidate);
  linkedTree_.fill(linked, linkedToLinked, linkedToCandidate);

  // loop over TICLCandidates
  // note: the position of a TICLCandidate is the energy-weighted barycenter of its linked Tracksters
  //       (NaN if it has none, e.g. a muon without a Trackster).
  for (size_t candIdx = 0; candIdx < candidates.size(); ++candIdx) {
    auto const& cand = candidates[candIdx];
    candIndex_.push_back(candIdx);
    candEnergy_.push_back(cand.energy());
    candRawEnergy_.push_back(cand.rawEnergy());
    candEta_.push_back(cand.eta());
    candPhi_.push_back(cand.phi());
    candPdgId_.push_back(cand.pdgId());
    candCharge_.push_back(cand.charge());
    candHasTrack_.push_back(!cand.trackPtrs().empty());
    double sumE = 0., sumX = 0., sumY = 0., sumZ = 0.;
    const auto& linkedIndices = candIdx < candidateToLinked.size() ? candidateToLinked[candIdx]
                                                                   : std::vector<unsigned int>();
    for (auto linkedIdx : linkedIndices) {
      auto const& ts = linked[linkedIdx];
      sumE += ts.raw_energy();
      sumX += ts.raw_energy() * ts.barycenter().x();
      sumY += ts.raw_energy() * ts.barycenter().y();
      sumZ += ts.raw_energy() * ts.barycenter().z();
    }
    candNLinked_.push_back(linkedIndices.size());
    const float nan = std::numeric_limits<float>::quiet_NaN();
    candX_.push_back(sumE > 0 ? sumX / sumE : nan);
    candY_.push_back(sumE > 0 ? sumY / sumE : nan);
    candZ_.push_back(sumE > 0 ? sumZ / sumE : nan);
  }
  candTree_->Fill();
}

void HGCalLayerClusterDumper::fillDescriptions(edm::ConfigurationDescriptions& descriptions) {
  edm::ParameterSetDescription desc;
  desc.add<edm::InputTag>("layerclusters", edm::InputTag("hgcalMergeLayerClusters"));
  desc.add<edm::InputTag>("tracksters", edm::InputTag("ticlTrackstersCLUE3DHigh"));
  desc.add<edm::InputTag>("recoveryTracksters", edm::InputTag("ticlTrackstersRecovery"));
  desc.add<edm::InputTag>("linkedTracksters", edm::InputTag("ticlTracksterLinks"));
  desc.add<edm::InputTag>("linkedTrackstersToInput",
                          edm::InputTag("ticlTracksterLinks", "linkedTracksterIdToInputTracksterId"));
  desc.add<edm::InputTag>("candidates", edm::InputTag("ticlCandidate"));
  desc.add<edm::InputTag>("candidatesToLinkedTracksters", edm::InputTag("ticlCandidate", "linkedTracksters"));
  desc.add<std::string>("selection", "all");
  desc.add<double>("minEnergy", 0.);
  descriptions.add("hgcalLayerClusterDumper", desc);
}

DEFINE_FWK_MODULE(HGCalLayerClusterDumper);
