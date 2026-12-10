// HGCalRecHitDumper
// Dump HGCAL RecHits with their positions (from the geometry, via hgcal::RecHitTools)
// into a flat TTree (one entry per event, one vector element per RecHit),
// together with the index of the LayerCluster and Trackster each RecHit belongs to.
// See ../README.md for usage and the output format.

#include <map>
#include <string>
#include <vector>
#include <unordered_map>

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
#include "DataFormats/HGCRecHit/interface/HGCRecHitCollections.h"
#include "DataFormats/CaloRecHit/interface/CaloCluster.h"
#include "DataFormats/HGCalReco/interface/Trackster.h"
#include "Geometry/CaloGeometry/interface/CaloGeometry.h"
#include "Geometry/Records/interface/CaloGeometryRecord.h"
#include "RecoLocalCalo/HGCalRecAlgos/interface/RecHitTools.h"

#include "TTree.h"

class HGCalRecHitDumper : public edm::one::EDAnalyzer<edm::one::SharedResources> {
public:
  explicit HGCalRecHitDumper(const edm::ParameterSet&);
  static void fillDescriptions(edm::ConfigurationDescriptions& descriptions);

private:
  void beginJob() override;
  void analyze(const edm::Event&, const edm::EventSetup&) override;
  void clear();

  // input tokens
  std::vector<edm::EDGetTokenT<HGCRecHitCollection>> rechitTokens_;
  edm::EDGetTokenT<std::vector<reco::CaloCluster>> lcToken_;
  edm::EDGetTokenT<std::vector<ticl::Trackster>> tracksterToken_;
  edm::ESGetToken<CaloGeometry, CaloGeometryRecord> geomToken_;

  // settings
  std::string selection_;  // "all", "layerclusters" or "tracksters"
  double minEnergy_;

  hgcal::RecHitTools rhtools_;

  // output
  TTree* tree_ = nullptr;
  unsigned int run_, lumi_;
  unsigned long long event_;
  std::vector<uint32_t> detid_;
  std::vector<float> x_, y_, z_, energy_, time_, thickness_, lcFraction_;
  std::vector<int> layer_, zside_, detector_, lcIndex_, tracksterIndex_;
};

HGCalRecHitDumper::HGCalRecHitDumper(const edm::ParameterSet& ps)
    : lcToken_(consumes<std::vector<reco::CaloCluster>>(ps.getParameter<edm::InputTag>("layerclusters"))),
      tracksterToken_(consumes<std::vector<ticl::Trackster>>(ps.getParameter<edm::InputTag>("tracksters"))),
      geomToken_(esConsumes<CaloGeometry, CaloGeometryRecord>()),
      selection_(ps.getParameter<std::string>("selection")),
      minEnergy_(ps.getParameter<double>("minEnergy")) {
  for (auto const& tag : ps.getParameter<std::vector<edm::InputTag>>("rechits")) {
    rechitTokens_.push_back(consumes<HGCRecHitCollection>(tag));
  }
  if (selection_ != "all" && selection_ != "layerclusters" && selection_ != "tracksters") {
    throw cms::Exception("Configuration") << "HGCalRecHitDumper: unknown selection '" << selection_
                                          << "' (allowed: all, layerclusters, tracksters)";
  }
  usesResource("TFileService");
}

void HGCalRecHitDumper::beginJob() {
  edm::Service<TFileService> fs;
  tree_ = fs->make<TTree>("rechits", "HGCAL RecHits with positions");
  tree_->Branch("run", &run_);
  tree_->Branch("lumi", &lumi_);
  tree_->Branch("event", &event_);
  tree_->Branch("detid", &detid_);
  tree_->Branch("x", &x_);
  tree_->Branch("y", &y_);
  tree_->Branch("z", &z_);
  tree_->Branch("energy", &energy_);
  tree_->Branch("time", &time_);
  tree_->Branch("layer", &layer_);
  tree_->Branch("zside", &zside_);
  tree_->Branch("detector", &detector_);
  tree_->Branch("thickness", &thickness_);
  tree_->Branch("lc_index", &lcIndex_);
  tree_->Branch("lc_fraction", &lcFraction_);
  tree_->Branch("trackster_index", &tracksterIndex_);
}

void HGCalRecHitDumper::clear() {
  for (auto* v : {&x_, &y_, &z_, &energy_, &time_, &thickness_, &lcFraction_}) v->clear();
  for (auto* v : {&layer_, &zside_, &detector_, &lcIndex_, &tracksterIndex_}) v->clear();
  detid_.clear();
}

void HGCalRecHitDumper::analyze(const edm::Event& event, const edm::EventSetup& setup) {
  clear();
  run_ = event.id().run();
  lumi_ = event.id().luminosityBlock();
  event_ = event.id().event();
  rhtools_.setGeometry(setup.getData(geomToken_));

  // map each LayerCluster to a Trackster
  // note: a LayerCluster can be shared between Tracksters; the first one is kept.
  auto const& layerclusters = event.get(lcToken_);
  auto const& tracksters = event.get(tracksterToken_);
  std::vector<int> lcToTrackster(layerclusters.size(), -1);
  for (size_t tsIdx = 0; tsIdx < tracksters.size(); ++tsIdx) {
    for (auto lcIdx : tracksters[tsIdx].vertices()) {
      if (lcToTrackster[lcIdx] < 0) lcToTrackster[lcIdx] = tsIdx;
    }
  }

  // map each RecHit to a LayerCluster
  // note: a RecHit can be shared between LayerClusters; the one with the largest fraction is kept.
  std::unordered_map<uint32_t, std::pair<int, float>> hitToLC;
  for (size_t lcIdx = 0; lcIdx < layerclusters.size(); ++lcIdx) {
    for (auto const& hf : layerclusters[lcIdx].hitsAndFractions()) {
      auto it = hitToLC.find(hf.first.rawId());
      if (it == hitToLC.end() || hf.second > it->second.second) {
        hitToLC[hf.first.rawId()] = {static_cast<int>(lcIdx), hf.second};
      }
    }
  }

  // loop over RecHits
  for (auto const& token : rechitTokens_) {
    for (auto const& rh : event.get(token)) {
      if (rh.energy() < minEnergy_) continue;
      const DetId id = rh.detid();
      int lcIdx = -1;
      float lcFrac = 0.;
      auto it = hitToLC.find(id.rawId());
      if (it != hitToLC.end()) {
        lcIdx = it->second.first;
        lcFrac = it->second.second;
      }
      const int tsIdx = (lcIdx >= 0) ? lcToTrackster[lcIdx] : -1;
      if (selection_ == "layerclusters" && lcIdx < 0) continue;
      if (selection_ == "tracksters" && tsIdx < 0) continue;
      const GlobalPoint pos = rhtools_.getPosition(id);
      detid_.push_back(id.rawId());
      x_.push_back(pos.x());
      y_.push_back(pos.y());
      z_.push_back(pos.z());
      energy_.push_back(rh.energy());
      time_.push_back(rh.time());
      layer_.push_back(rhtools_.getLayerWithOffset(id));
      zside_.push_back(rhtools_.zside(id));
      detector_.push_back(id.det());
      thickness_.push_back(rhtools_.isSilicon(id) ? rhtools_.getSiThickness(id) : 0.);
      lcIndex_.push_back(lcIdx);
      lcFraction_.push_back(lcFrac);
      tracksterIndex_.push_back(tsIdx);
    }
  }
  tree_->Fill();
}

void HGCalRecHitDumper::fillDescriptions(edm::ConfigurationDescriptions& descriptions) {
  edm::ParameterSetDescription desc;
  desc.add<std::vector<edm::InputTag>>("rechits",
                                       {edm::InputTag("HGCalRecHit", "HGCEERecHits"),
                                        edm::InputTag("HGCalRecHit", "HGCHEFRecHits"),
                                        edm::InputTag("HGCalRecHit", "HGCHEBRecHits")});
  desc.add<edm::InputTag>("layerclusters", edm::InputTag("hgcalMergeLayerClusters"));
  desc.add<edm::InputTag>("tracksters", edm::InputTag("ticlTrackstersCLUE3DHigh"));
  desc.add<std::string>("selection", "all");
  desc.add<double>("minEnergy", 0.);
  descriptions.add("hgcalRecHitDumper", desc);
}

DEFINE_FWK_MODULE(HGCalRecHitDumper);
