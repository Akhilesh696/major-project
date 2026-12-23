const { expect } = require("chai");
const { ethers } = require("hardhat");

describe("AgriTrustBatchRegistry Smart Contract", function () {
  let registry;
  let owner, farmer, logistics, buyer, unauthorizedUser;

  // Enums matching AgriTrustBatchRegistry.BatchStatus
  const BatchStatus = {
    Registered: 0,
    InTransit: 1,
    Delivered: 2,
    Purchased: 3,
    Cancelled: 4,
  };

  beforeEach(async function () {
    [owner, farmer, logistics, buyer, unauthorizedUser] = await ethers.getSigners();

    const AgriTrustBatchRegistry = await ethers.getContractFactory("AgriTrustBatchRegistry");
    registry = await AgriTrustBatchRegistry.deploy();
    await registry.waitForDeployment();
  });

  describe("Deployment & Initial State", function () {
    it("should set deployer as contract owner", async function () {
      expect(await registry.owner()).to.equal(owner.address);
    });

    it("should authorize owner as default updater", async function () {
      expect(await registry.authorizedUpdaters(owner.address)).to.be.true;
    });

    it("should start with 0 total batches", async function () {
      expect(await registry.getTotalBatches()).to.equal(0);
    });
  });

  describe("Batch Registration", function () {
    const batchId = "TOM-2026-001";
    const cropType = "Tomato";
    const ipfsCid = "QmZ4tDuvesekSs4qM5ZBKpXiZGun7S2CYtEZRB3DYXkjGx";
    const qualityGrade = "A";

    it("should allow a farmer to register their produce batch", async function () {
      await expect(
        registry.connect(farmer).registerBatch(batchId, cropType, ipfsCid, qualityGrade, farmer.address)
      )
        .to.emit(registry, "BatchRegistered")
        .withArgs(batchId, cropType, ipfsCid, qualityGrade, farmer.address, (val) => val > 0);

      expect(await registry.batchExists(batchId)).to.be.true;
      expect(await registry.getTotalBatches()).to.equal(1);

      const batch = await registry.getBatch(batchId);
      expect(batch.id).to.equal(batchId);
      expect(batch.cropType).to.equal(cropType);
      expect(batch.ipfsCid).to.equal(ipfsCid);
      expect(batch.qualityGrade).to.equal(qualityGrade);
      expect(batch.farmer).to.equal(farmer.address);
      expect(batch.status).to.equal(BatchStatus.Registered);

      const v = await registry.verifyBatch(batchId);
      expect(v.verified).to.be.true;
      expect(v.cropType).to.equal(cropType);
    });

    it("should allow owner to register batch on behalf of a farmer", async function () {
      await expect(
        registry.connect(owner).registerBatch(batchId, cropType, ipfsCid, qualityGrade, farmer.address)
      ).to.emit(registry, "BatchRegistered");

      const batch = await registry.getBatch(batchId);
      expect(batch.farmer).to.equal(farmer.address);
    });

    it("should prevent duplicate batch registration", async function () {
      await registry.connect(farmer).registerBatch(batchId, cropType, ipfsCid, qualityGrade, farmer.address);

      await expect(
        registry.connect(farmer).registerBatch(batchId, cropType, "QmAnotherCid", "B", farmer.address)
      ).to.be.revertedWith("AgriTrust: batch already registered");
    });

    it("should prevent registration with empty fields or zero address", async function () {
      await expect(
        registry.connect(farmer).registerBatch("", cropType, ipfsCid, qualityGrade, farmer.address)
      ).to.be.revertedWith("AgriTrust: batchId cannot be empty");

      await expect(
        registry.connect(farmer).registerBatch(batchId, "", ipfsCid, qualityGrade, farmer.address)
      ).to.be.revertedWith("AgriTrust: cropType cannot be empty");

      await expect(
        registry.connect(farmer).registerBatch(batchId, cropType, "", qualityGrade, farmer.address)
      ).to.be.revertedWith("AgriTrust: ipfsCid cannot be empty");

      await expect(
        registry.connect(farmer).registerBatch(batchId, cropType, ipfsCid, "", farmer.address)
      ).to.be.revertedWith("AgriTrust: qualityGrade cannot be empty");

      await expect(
        registry.connect(farmer).registerBatch(batchId, cropType, ipfsCid, qualityGrade, ethers.ZeroAddress)
      ).to.be.revertedWith("AgriTrust: invalid farmer address");
    });

    it("should prevent unauthorized stranger from registering batch for another farmer", async function () {
      await expect(
        registry.connect(unauthorizedUser).registerBatch(batchId, cropType, ipfsCid, qualityGrade, farmer.address)
      ).to.be.revertedWith("AgriTrust: unauthorized to register batch");
    });
  });

  describe("Supply-Chain Status Updates", function () {
    const batchId = "TOM-2026-002";
    const cropType = "Tomato";
    const ipfsCid = "QmbWqxBEKC3P8tTXak883ja27qivKMgJP3KA4NWFwy3B6g";
    const qualityGrade = "B";

    beforeEach(async function () {
      await registry.connect(farmer).registerBatch(batchId, cropType, ipfsCid, qualityGrade, farmer.address);
    });

    it("should allow farmer to update batch status to InTransit", async function () {
      await expect(
        registry.connect(farmer).updateBatchStatus(batchId, BatchStatus.InTransit)
      )
        .to.emit(registry, "BatchStatusUpdated")
        .withArgs(batchId, BatchStatus.Registered, BatchStatus.InTransit, farmer.address, (val) => val > 0);

      const batch = await registry.getBatch(batchId);
      expect(batch.status).to.equal(BatchStatus.InTransit);
    });

    it("should allow authorized logistics updater to update status", async function () {
      // Authorize logistics actor
      await registry.connect(owner).setAuthorizedUpdater(logistics.address, true);
      expect(await registry.authorizedUpdaters(logistics.address)).to.be.true;

      // Update to InTransit
      await registry.connect(logistics).updateBatchStatus(batchId, BatchStatus.InTransit);
      // Update to Delivered
      await registry.connect(logistics).updateBatchStatus(batchId, BatchStatus.Delivered);

      const batch = await registry.getBatch(batchId);
      expect(batch.status).to.equal(BatchStatus.Delivered);
    });

    it("should allow owner to update status", async function () {
      await registry.connect(owner).updateBatchStatus(batchId, BatchStatus.Purchased);
      const batch = await registry.getBatch(batchId);
      expect(batch.status).to.equal(BatchStatus.Purchased);
    });

    it("should prevent unauthorized actor from updating status", async function () {
      await expect(
        registry.connect(unauthorizedUser).updateBatchStatus(batchId, BatchStatus.InTransit)
      ).to.be.revertedWith("AgriTrust: unauthorized to update status");
    });

    it("should prevent updating status to the same current value", async function () {
      await expect(
        registry.connect(farmer).updateBatchStatus(batchId, BatchStatus.Registered)
      ).to.be.revertedWith("AgriTrust: status is already set to this value");
    });

    it("should prevent status updates on non-existent batches", async function () {
      await expect(
        registry.connect(farmer).updateBatchStatus("NON-EXISTENT", BatchStatus.InTransit)
      ).to.be.revertedWith("AgriTrust: batch does not exist");
    });
  });

  describe("Access Control & Updaters Management", function () {
    it("should allow owner to revoke updater privileges", async function () {
      await registry.connect(owner).setAuthorizedUpdater(logistics.address, true);
      expect(await registry.authorizedUpdaters(logistics.address)).to.be.true;

      await registry.connect(owner).setAuthorizedUpdater(logistics.address, false);
      expect(await registry.authorizedUpdaters(logistics.address)).to.be.false;
    });

    it("should prevent non-owner from setting authorized updaters", async function () {
      await expect(
        registry.connect(unauthorizedUser).setAuthorizedUpdater(buyer.address, true)
      ).to.be.revertedWith("AgriTrust: caller is not the owner");
    });
  });
});
