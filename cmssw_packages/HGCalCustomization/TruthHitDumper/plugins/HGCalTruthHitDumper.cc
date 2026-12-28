// HGCalTruthHitDumper
// Dump the truth Branches of the MC-truth graph at a given truth level, and the HGCAL simulated hits
// they produce, into flat TTrees (one entry per event, one vector element per Branch or hit).
// A truth Branch is identified by its root particle in the truth::Graph; its hits are the calorimeter
// hits of the root and all its descendants in the truth::LogicalGraphHitIndex, summed per cell
// (energy) with the earliest time of the cell, and matched by DetId to the HGCAL RecHits.
// The time is taken from the hit index if it carries times, else from the earliest Geant4 simulated hit
// (PCaloHit) in the cell (NaN if neither is available, e.g. for pileup particles).
// See ../README.md for usage and the output format.

#include <algorithm>
#include <cmath>
#include <limits>
#include <map>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include "FWCore/Framework/interface/one/EDAnalyzer.h"
#include "FWCore/Framework/interface/Event.h"
#include "FWCore/Framework/interface/EventSetup.h"
#include "FWCore/Framework/interface/MakerMacros.h"
#include "FWCore/MessageLogger/interface/MessageLogger.h"
#include "FWCore/ParameterSet/interface/ParameterSet.h"
#include "FWCore/ParameterSet/interface/ConfigurationDescriptions.h"
#include "FWCore/ParameterSet/interface/ParameterSetDescription.h"
#include "FWCore/ServiceRegistry/interface/Service.h"
#include "FWCore/Utilities/interface/InputTag.h"
#include "FWCore/Utilities/interface/Exception.h"
#include "CommonTools/UtilAlgos/interface/TFileService.h"

#include "DataFormats/DetId/interface/DetId.h"
#include "DataFormats/HGCRecHit/interface/HGCRecHitCollections.h"
#include "SimDataFormats/CaloHit/interface/PCaloHitContainer.h"
#include "SimDataFormats/TruthInfo/interface/Graph.h"
#include "SimDataFormats/TruthInfo/interface/LogicalGraphHitIndex.h"
#include "PhysicsTools/TruthInfo/interface/SubgraphHitView.h"
#include "PhysicsTools/TruthInfo/interface/TruthLevels.h"
#include "Geometry/CaloGeometry/interface/CaloGeometry.h"
#include "Geometry/Records/interface/CaloGeometryRecord.h"
#include "RecoLocalCalo/HGCalRecAlgos/interface/RecHitTools.h"

#include "TTree.h"

namespace {
  bool isHGCal(DetId id) {
    return id.det() == DetId::HGCalEE || id.det() == DetId::HGCalHSi || id.det() == DetId::HGCalHSc;
  }

  // the level flag bit of a truth level name ("signal" or one of the names in truth::kLevelTable)
  uint32_t levelFlag(std::string const& name) {
    if (name == truth::kSignalLevelName)
      return static_cast<uint32_t>(truth::LevelFlag::Signal);
    const truth::Level level = truth::levelFromName(name);
    for (auto const& row : truth::kLevelTable) {
      if (row.level == level)
        return static_cast<uint32_t>(row.flag);
    }
    throw cms::Exception("Configuration") << "no level flag for truth level '" << name << "'";
  }
}  // namespace

class HGCalTruthHitDumper : public edm::one::EDAnalyzer<edm::one::SharedResources> {
public:
  explicit HGCalTruthHitDumper(const edm::ParameterSet&);
  static void fillDescriptions(edm::ConfigurationDescriptions& descriptions);

private:
  void beginJob() override;
  void analyze(const edm::Event&, const edm::EventSetup&) override;
  void clear();

  // input tokens
  edm::EDGetTokenT<truth::Graph> graphToken_;
  edm::EDGetTokenT<truth::LogicalGraphHitIndex> hitIndexToken_;
  std::vector<edm::EDGetTokenT<HGCRecHitCollection>> rechitTokens_;
  std::vector<edm::EDGetTokenT<edm::PCaloHitContainer>> simhitTokens_;
  edm::ESGetToken<CaloGeometry, CaloGeometryRecord> geomToken_;

  // settings
  std::string level_;
  uint32_t levelFlag_;
  bool includeCompletion_;
  bool signalOnly_;
  double minEnergy_;
  bool checkSubgraph_;

  hgcal::RecHitTools rhtools_;

  // output: Branches
  TTree* branchTree_ = nullptr;
  unsigned int run_, lumi_;
  unsigned long long event_;
  std::vector<int> brIndex_, brParticleId_, brPdgId_, brIsSignal_, brIsCompletion_, brNHits_;
  std::vector<float> brEnergy_, brPt_, brEta_, brPhi_, brVx_, brVy_, brVz_, brVt_, brHitEnergy_;

  // output: hits
  TTree* hitTree_ = nullptr;
  std::vector<int> hitBranch_, hitLayer_, hitZside_, hitDetector_;
  std::vector<uint32_t> hitDetId_;
  std::vector<float> hitX_, hitY_, hitZ_, hitEnergy_, hitTime_, hitRecHitEnergy_;
};

HGCalTruthHitDumper::HGCalTruthHitDumper(const edm::ParameterSet& ps)
    : graphToken_(consumes<truth::Graph>(ps.getParameter<edm::InputTag>("graph"))),
      hitIndexToken_(consumes<truth::LogicalGraphHitIndex>(ps.getParameter<edm::InputTag>("hitIndex"))),
      geomToken_(esConsumes<CaloGeometry, CaloGeometryRecord>()),
      level_(ps.getParameter<std::string>("level")),
      levelFlag_(levelFlag(level_)),
      includeCompletion_(ps.getParameter<bool>("includeCompletion")),
      signalOnly_(ps.getParameter<bool>("signalOnly")),
      minEnergy_(ps.getParameter<double>("minEnergy")),
      checkSubgraph_(ps.getParameter<bool>("checkSubgraph")) {
  for (auto const& tag : ps.getParameter<std::vector<edm::InputTag>>("rechits")) {
    rechitTokens_.push_back(consumes<HGCRecHitCollection>(tag));
  }
  for (auto const& tag : ps.getParameter<std::vector<edm::InputTag>>("simhits")) {
    simhitTokens_.push_back(consumes<edm::PCaloHitContainer>(tag));
  }
  usesResource("TFileService");
}

void HGCalTruthHitDumper::beginJob() {
  edm::Service<TFileService> fs;
  branchTree_ = fs->make<TTree>("branches", "Truth Branches");
  branchTree_->Branch("run", &run_);
  branchTree_->Branch("lumi", &lumi_);
  branchTree_->Branch("event", &event_);
  branchTree_->Branch("index", &brIndex_);
  branchTree_->Branch("particle_id", &brParticleId_);
  branchTree_->Branch("pdgid", &brPdgId_);
  branchTree_->Branch("energy", &brEnergy_);
  branchTree_->Branch("pt", &brPt_);
  branchTree_->Branch("eta", &brEta_);
  branchTree_->Branch("phi", &brPhi_);
  branchTree_->Branch("vx", &brVx_);
  branchTree_->Branch("vy", &brVy_);
  branchTree_->Branch("vz", &brVz_);
  branchTree_->Branch("vt", &brVt_);
  branchTree_->Branch("is_signal", &brIsSignal_);
  branchTree_->Branch("is_completion", &brIsCompletion_);
  branchTree_->Branch("nhits", &brNHits_);
  branchTree_->Branch("hit_energy", &brHitEnergy_);

  hitTree_ = fs->make<TTree>("hits", "HGCAL simulated hits of the truth Branches");
  hitTree_->Branch("run", &run_);
  hitTree_->Branch("lumi", &lumi_);
  hitTree_->Branch("event", &event_);
  hitTree_->Branch("branch_index", &hitBranch_);
  hitTree_->Branch("detid", &hitDetId_);
  hitTree_->Branch("x", &hitX_);
  hitTree_->Branch("y", &hitY_);
  hitTree_->Branch("z", &hitZ_);
  hitTree_->Branch("energy", &hitEnergy_);
  hitTree_->Branch("time", &hitTime_);
  hitTree_->Branch("layer", &hitLayer_);
  hitTree_->Branch("zside", &hitZside_);
  hitTree_->Branch("detector", &hitDetector_);
  hitTree_->Branch("rechit_energy", &hitRecHitEnergy_);
}

void HGCalTruthHitDumper::clear() {
  for (auto* v : {&brIndex_, &brParticleId_, &brPdgId_, &brIsSignal_, &brIsCompletion_, &brNHits_}) v->clear();
  for (auto* v : {&brEnergy_, &brPt_, &brEta_, &brPhi_, &brVx_, &brVy_, &brVz_, &brVt_, &brHitEnergy_}) v->clear();
  for (auto* v : {&hitBranch_, &hitLayer_, &hitZside_, &hitDetector_}) v->clear();
  hitDetId_.clear();
  for (auto* v : {&hitX_, &hitY_, &hitZ_, &hitEnergy_, &hitTime_, &hitRecHitEnergy_}) v->clear();
}

void HGCalTruthHitDumper::analyze(const edm::Event& event, const edm::EventSetup& setup) {
  clear();
  run_ = event.id().run();
  lumi_ = event.id().luminosityBlock();
  event_ = event.id().event();
  rhtools_.setGeometry(setup.getData(geomToken_));

  auto const& graph = event.get(graphToken_);
  auto const& hitIndex = event.get(hitIndexToken_);
  if (hitIndex.nParticles() != graph.nParticles()) {
    throw cms::Exception("HGCalTruthHitDumper") << "hit index has " << hitIndex.nParticles()
                                                << " particles, graph has " << graph.nParticles();
  }
  const auto channel = truth::HitChannel::Calo;

  // RecHit energy per DetId
  std::unordered_map<uint32_t, float> rechitEnergy;
  for (auto const& token : rechitTokens_) {
    for (auto const& rh : event.get(token))
      rechitEnergy[rh.detid().rawId()] = rh.energy();
  }

  // earliest simulated hit time per DetId (fallback if the hit index carries no times)
  std::unordered_map<uint32_t, float> simhitTime;
  for (auto const& token : simhitTokens_) {
    for (auto const& sh : event.get(token)) {
      auto it = simhitTime.find(sh.id());
      if (it == simhitTime.end())
        simhitTime.emplace(sh.id(), sh.time());
      else if (sh.time() < it->second)
        it->second = sh.time();
    }
  }
  size_t nTimeFromIndex = 0, nTimeFromSimHits = 0, nNoTime = 0;

  // select the truth Branches: the members of the level,
  // optionally completed with the caloBoundary particles not covered by (the descendants of) a member
  // (the same definition as get_level_partition in analysis/tools/truthbranchtools.py)
  const uint32_t cbFlag = static_cast<uint32_t>(truth::LevelFlag::CaloBoundary);
  std::vector<uint32_t> members, calo_boundary;
  for (uint32_t pid = 0; pid < graph.nParticles(); ++pid) {
    const uint32_t flags = graph.particles()[pid].levelFlags;
    if (flags & levelFlag_)
      members.push_back(pid);
    if (flags & cbFlag)
      calo_boundary.push_back(pid);
  }
  std::vector<std::pair<uint32_t, bool>> roots;  // (particle id, is completion)
  for (auto pid : members)
    roots.emplace_back(pid, false);
  if (includeCompletion_ && levelFlag_ != cbFlag) {
    std::unordered_set<uint32_t> covered(members.begin(), members.end());
    for (auto pid : members) {
      for (auto const& d : graph.particle(pid).descendants())
        covered.insert(d.id());
    }
    for (auto pid : calo_boundary) {
      if (!covered.count(pid))
        roots.emplace_back(pid, true);
    }
  }

  truth::SubgraphHitView subgraphView(hitIndex);
  double maxRelDiff = 0.;

  // loop over Branches
  for (auto const& [rootId, isCompletion] : roots) {
    const truth::Particle root = graph.particle(rootId);
    if (signalOnly_ && !root.isSignal())
      continue;

    // collect the HGCAL hits of the root and all its descendants, per cell
    std::vector<uint32_t> pids{rootId};
    for (auto const& d : root.descendants())
      pids.push_back(d.id());
    std::map<uint32_t, std::pair<float, float>> cells;  // detid -> (energy, earliest time)
    for (auto pid : pids) {
      const auto hits = hitIndex.directHits(channel, pid);
      const auto times = hitIndex.directHitTimes(channel, pid);
      for (size_t i = 0; i < hits.size(); ++i) {
        if (!isHGCal(DetId(hits[i].detId)))
          continue;
        // note: directHitTimes is empty if the channel carries no time; the time is then NaN
        const float t = (times.size() == hits.size()) ? times[i] : std::numeric_limits<float>::quiet_NaN();
        auto it = cells.find(hits[i].detId);
        if (it == cells.end()) {
          cells.emplace(hits[i].detId, std::make_pair(hits[i].energy, t));
        } else {
          it->second.first += hits[i].energy;
          if (std::isnan(it->second.second) || t < it->second.second)
            it->second.second = t;
        }
      }
    }
    double sumE = 0.;
    for (auto const& [detid, et] : cells)
      sumE += et.first;
    if (sumE < minEnergy_)
      continue;

    // optional cross-check with the subgraph hits of the hit index
    if (checkSubgraph_) {
      double subE = 0.;
      for (auto const& h : subgraphView.subgraphHits(channel, rootId)) {
        if (isHGCal(DetId(h.detId)))
          subE += h.energy;
      }
      if (subE > 0. || sumE > 0.)
        maxRelDiff = std::max(maxRelDiff, std::abs(subE - sumE) / std::max(subE, sumE));
    }

    // fill Branch info
    const int brIdx = brIndex_.size();
    auto const& p4 = root.momentum();
    brIndex_.push_back(brIdx);
    brParticleId_.push_back(rootId);
    brPdgId_.push_back(root.pdgId());
    brEnergy_.push_back(p4.energy());
    brPt_.push_back(p4.pt());
    brEta_.push_back(p4.eta());
    brPhi_.push_back(p4.phi());
    const auto vertices = root.productionVertices();
    const float nan = std::numeric_limits<float>::quiet_NaN();
    brVx_.push_back(vertices.empty() ? nan : vertices[0].position().x());
    brVy_.push_back(vertices.empty() ? nan : vertices[0].position().y());
    brVz_.push_back(vertices.empty() ? nan : vertices[0].position().z());
    brVt_.push_back(vertices.empty() ? nan : vertices[0].position().t());
    brIsSignal_.push_back(root.isSignal());
    brIsCompletion_.push_back(isCompletion);
    brNHits_.push_back(cells.size());
    brHitEnergy_.push_back(sumE);

    // fill hit info
    for (auto& [detid, et] : cells) {
      const DetId id(detid);
      if (!std::isnan(et.second)) {
        nTimeFromIndex++;
      } else {
        auto st = simhitTime.find(detid);
        if (st != simhitTime.end()) {
          et.second = st->second;
          nTimeFromSimHits++;
        } else {
          nNoTime++;
        }
      }
      const GlobalPoint pos = rhtools_.getPosition(id);
      hitBranch_.push_back(brIdx);
      hitDetId_.push_back(detid);
      hitX_.push_back(pos.x());
      hitY_.push_back(pos.y());
      hitZ_.push_back(pos.z());
      hitEnergy_.push_back(et.first);
      hitTime_.push_back(et.second);
      hitLayer_.push_back(rhtools_.getLayerWithOffset(id));
      hitZside_.push_back(rhtools_.zside(id));
      hitDetector_.push_back(id.det());
      auto rh = rechitEnergy.find(detid);
      hitRecHitEnergy_.push_back(rh == rechitEnergy.end() ? -1.f : rh->second);
    }
  }
  if (checkSubgraph_) {
    edm::LogPrint("HGCalTruthHitDumper") << "event " << event_ << ": " << brIndex_.size() << " Branches, "
                                         << hitDetId_.size() << " hits; max relative difference of the Branch"
                                         << " hit energy w.r.t. SubgraphHitView: " << maxRelDiff
                                         << "; hit times from hit index: " << nTimeFromIndex
                                         << ", from simulated hits: " << nTimeFromSimHits << ", none: " << nNoTime;
  }
  branchTree_->Fill();
  hitTree_->Fill();
}

void HGCalTruthHitDumper::fillDescriptions(edm::ConfigurationDescriptions& descriptions) {
  edm::ParameterSetDescription desc;
  desc.add<edm::InputTag>("graph", edm::InputTag("truthLogicalGraphProducer"));
  desc.add<edm::InputTag>("hitIndex", edm::InputTag("truthLogicalGraphHitIndexProducer"));
  desc.add<std::vector<edm::InputTag>>("rechits",
                                       {edm::InputTag("HGCalRecHit", "HGCEERecHits"),
                                        edm::InputTag("HGCalRecHit", "HGCHEFRecHits"),
                                        edm::InputTag("HGCalRecHit", "HGCHEBRecHits")});
  desc.add<std::vector<edm::InputTag>>("simhits",
                                       {edm::InputTag("g4SimHits", "HGCHitsEE"),
                                        edm::InputTag("g4SimHits", "HGCHitsHEfront"),
                                        edm::InputTag("g4SimHits", "HGCHitsHEback")});
  desc.add<std::string>("level", "signal");
  desc.add<bool>("includeCompletion", false);
  desc.add<bool>("signalOnly", false);
  desc.add<double>("minEnergy", 0.);
  desc.add<bool>("checkSubgraph", false);
  descriptions.add("hgcalTruthHitDumper", desc);
}

DEFINE_FWK_MODULE(HGCalTruthHitDumper);
