// HGCalLayerClusterDumper
// Dump HGCAL LayerClusters into a flat TTree (one entry per event, one vector element per LayerCluster),
// together with their layer (from the geometry, via hgcal::RecHitTools)
// and the index of the Trackster each LayerCluster belongs to.
// Equivalent of the HGCalRecHitDumper (see ../../RecHitDumper), but for LayerClusters.
// See ../README.md for usage and the output format.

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
#include "Geometry/CaloGeometry/interface/CaloGeometry.h"
#include "Geometry/Records/interface/CaloGeometryRecord.h"
#include "RecoLocalCalo/HGCalRecAlgos/interface/RecHitTools.h"

#include "TTree.h"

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
  edm::ESGetToken<CaloGeometry, CaloGeometryRecord> geomToken_;

  // settings
  std::string selection_;  // "all" or "tracksters"
  double minEnergy_;

  hgcal::RecHitTools rhtools_;

  // output
  TTree* tree_ = nullptr;
  unsigned int run_, lumi_;
  unsigned long long event_;
  std::vector<float> x_, y_, z_, energy_;
  std::vector<int> layer_, zside_, detector_, nhits_, lcIndex_, tracksterIndex_, ntracksters_;
};

HGCalLayerClusterDumper::HGCalLayerClusterDumper(const edm::ParameterSet& ps)
    : lcToken_(consumes<std::vector<reco::CaloCluster>>(ps.getParameter<edm::InputTag>("layerclusters"))),
      tracksterToken_(consumes<std::vector<ticl::Trackster>>(ps.getParameter<edm::InputTag>("tracksters"))),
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
}

void HGCalLayerClusterDumper::clear() {
  for (auto* v : {&x_, &y_, &z_, &energy_}) v->clear();
  for (auto* v : {&layer_, &zside_, &detector_, &nhits_, &lcIndex_, &tracksterIndex_, &ntracksters_}) v->clear();
}

void HGCalLayerClusterDumper::analyze(const edm::Event& event, const edm::EventSetup& setup) {
  clear();
  run_ = event.id().run();
  lumi_ = event.id().luminosityBlock();
  event_ = event.id().event();
  rhtools_.setGeometry(setup.getData(geomToken_));

  // map each LayerCluster to a Trackster
  // note: a LayerCluster can be shared between Tracksters; the first one is kept,
  //       and the number of Tracksters it belongs to is stored separately.
  auto const& layerclusters = event.get(lcToken_);
  auto const& tracksters = event.get(tracksterToken_);
  std::vector<int> lcToTrackster(layerclusters.size(), -1);
  std::vector<int> lcNTracksters(layerclusters.size(), 0);
  for (size_t tsIdx = 0; tsIdx < tracksters.size(); ++tsIdx) {
    for (auto lcIdx : tracksters[tsIdx].vertices()) {
      if (lcToTrackster[lcIdx] < 0) lcToTrackster[lcIdx] = tsIdx;
      lcNTracksters[lcIdx] += 1;
    }
  }

  // loop over LayerClusters
  for (size_t lcIdx = 0; lcIdx < layerclusters.size(); ++lcIdx) {
    auto const& lc = layerclusters[lcIdx];
    if (lc.energy() < minEnergy_) continue;
    if (selection_ == "tracksters" && lcToTrackster[lcIdx] < 0) continue;
    auto const& hits = lc.hitsAndFractions();
    if (hits.empty()) continue;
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
  }
  tree_->Fill();
}

void HGCalLayerClusterDumper::fillDescriptions(edm::ConfigurationDescriptions& descriptions) {
  edm::ParameterSetDescription desc;
  desc.add<edm::InputTag>("layerclusters", edm::InputTag("hgcalMergeLayerClusters"));
  desc.add<edm::InputTag>("tracksters", edm::InputTag("ticlTrackstersCLUE3DHigh"));
  desc.add<std::string>("selection", "all");
  desc.add<double>("minEnergy", 0.);
  descriptions.add("hgcalLayerClusterDumper", desc);
}

DEFINE_FWK_MODULE(HGCalLayerClusterDumper);
