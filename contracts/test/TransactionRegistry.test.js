const { expect } = require("chai");
const { ethers } = require("hardhat");
const { loadFixture } = require("@nomicfoundation/hardhat-toolbox/network-helpers");

const Status = { Pending: 0, Confirmed: 1, Failed: 2 };
const SENDER = "MYC" + "a".repeat(40);
const RECEIVER = "MYC" + "b".repeat(40);

describe("TransactionRegistry", function () {
  async function deployFixture() {
    const [admin, registrar, outsider] = await ethers.getSigners();
    const Registry = await ethers.getContractFactory("TransactionRegistry");
    const registry = await Registry.deploy(admin.address);
    await registry.waitForDeployment();
    const txHash = ethers.keccak256(ethers.toUtf8Bytes("trustchain-tx-1"));
    return { registry, admin, registrar, outsider, txHash };
  }

  async function register(registry, txHash, status = Status.Confirmed, signer) {
    const contract = signer ? registry.connect(signer) : registry;
    return contract.registerTransaction(txHash, SENDER, RECEIVER, 1_500_000_000n, 1_700_000_000n, status);
  }

  it("grants admin and registrar roles to the deployer-provided admin", async function () {
    const { registry, admin } = await loadFixture(deployFixture);
    expect(await registry.hasRole(await registry.DEFAULT_ADMIN_ROLE(), admin.address)).to.equal(true);
    expect(await registry.hasRole(await registry.REGISTRAR_ROLE(), admin.address)).to.equal(true);
  });

  it("stores a transaction record and emits TransactionRegistered", async function () {
    const { registry, admin, txHash } = await loadFixture(deployFixture);
    await expect(register(registry, txHash))
      .to.emit(registry, "TransactionRegistered")
      .withArgs(txHash, SENDER, RECEIVER, 1_500_000_000n, 1_700_000_000n, Status.Confirmed, admin.address);

    expect(await registry.exists(txHash)).to.equal(true);
    expect(await registry.totalRecords()).to.equal(1n);
    expect(await registry.hashAt(0)).to.equal(txHash);
    const record = await registry.getTransaction(txHash);
    expect(record.sender).to.equal(SENDER);
    expect(record.receiver).to.equal(RECEIVER);
    expect(record.amount).to.equal(1_500_000_000n);
    expect(record.timestamp).to.equal(1_700_000_000n);
    expect(record.status).to.equal(BigInt(Status.Confirmed));
    expect(record.registeredBy).to.equal(admin.address);
  });

  it("prevents duplicate registration", async function () {
    const { registry, txHash } = await loadFixture(deployFixture);
    await register(registry, txHash);
    await expect(register(registry, txHash))
      .to.be.revertedWithCustomError(registry, "DuplicateTransaction")
      .withArgs(txHash);
  });

  it("reports unknown transactions as not existing", async function () {
    const { registry } = await loadFixture(deployFixture);
    const unknown = ethers.keccak256(ethers.toUtf8Bytes("missing"));
    expect(await registry.exists(unknown)).to.equal(false);
    await expect(registry.getTransaction(unknown)).to.be.revertedWithCustomError(registry, "UnknownTransaction");
  });

  it("rejects writes from accounts without REGISTRAR_ROLE", async function () {
    const { registry, outsider, txHash } = await loadFixture(deployFixture);
    await expect(register(registry, txHash, Status.Confirmed, outsider)).to.be.revertedWithCustomError(
      registry,
      "AccessControlUnauthorizedAccount"
    );
  });

  it("lets the admin grant REGISTRAR_ROLE to another account", async function () {
    const { registry, registrar, txHash } = await loadFixture(deployFixture);
    await registry.grantRole(await registry.REGISTRAR_ROLE(), registrar.address);
    await register(registry, txHash, Status.Pending, registrar);
    expect(await registry.exists(txHash)).to.equal(true);
  });

  it("validates record fields", async function () {
    const { registry, txHash } = await loadFixture(deployFixture);
    await expect(registry.registerTransaction(ethers.ZeroHash, SENDER, RECEIVER, 1n, 1n, 0)).to.be.revertedWithCustomError(
      registry,
      "InvalidRecord"
    );
    await expect(registry.registerTransaction(txHash, "", RECEIVER, 1n, 1n, 0)).to.be.revertedWithCustomError(
      registry,
      "InvalidRecord"
    );
    await expect(registry.registerTransaction(txHash, SENDER, RECEIVER, 0n, 1n, 0)).to.be.revertedWithCustomError(
      registry,
      "InvalidRecord"
    );
  });

  it("moves Pending to Confirmed and then treats the status as final", async function () {
    const { registry, admin, txHash } = await loadFixture(deployFixture);
    await register(registry, txHash, Status.Pending);
    await expect(registry.updateStatus(txHash, Status.Confirmed))
      .to.emit(registry, "TransactionStatusUpdated")
      .withArgs(txHash, Status.Pending, Status.Confirmed, admin.address);
    expect((await registry.getTransaction(txHash)).status).to.equal(BigInt(Status.Confirmed));
    await expect(registry.updateStatus(txHash, Status.Failed)).to.be.revertedWithCustomError(registry, "StatusIsFinal");
  });

  it("rejects status updates for unknown transactions or by outsiders", async function () {
    const { registry, outsider, txHash } = await loadFixture(deployFixture);
    await expect(registry.updateStatus(txHash, Status.Confirmed)).to.be.revertedWithCustomError(registry, "UnknownTransaction");
    await register(registry, txHash, Status.Pending);
    await expect(registry.connect(outsider).updateStatus(txHash, Status.Confirmed)).to.be.revertedWithCustomError(
      registry,
      "AccessControlUnauthorizedAccount"
    );
  });
});
