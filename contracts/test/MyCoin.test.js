const { expect } = require("chai");
const { ethers } = require("hardhat");
const { loadFixture } = require("@nomicfoundation/hardhat-toolbox/network-helpers");

describe("MyCoin (ERC-20)", function () {
  const INITIAL_SUPPLY = 1_000_000n;

  async function deployFixture() {
    const [owner, alice, bob] = await ethers.getSigners();
    const MyCoin = await ethers.getContractFactory("MyCoin");
    const token = await MyCoin.deploy(INITIAL_SUPPLY, owner.address);
    await token.waitForDeployment();
    const unit = 10n ** (await token.decimals());
    return { token, owner, alice, bob, unit };
  }

  describe("Deployment", function () {
    it("sets name, symbol and 18 decimals", async function () {
      const { token } = await loadFixture(deployFixture);
      expect(await token.name()).to.equal("MyCoin");
      expect(await token.symbol()).to.equal("MYC");
      expect(await token.decimals()).to.equal(18n);
    });

    it("mints the initial supply to the owner and tracks total supply", async function () {
      const { token, owner, unit } = await loadFixture(deployFixture);
      expect(await token.totalSupply()).to.equal(INITIAL_SUPPLY * unit);
      expect(await token.balanceOf(owner.address)).to.equal(INITIAL_SUPPLY * unit);
      expect(await token.owner()).to.equal(owner.address);
    });
  });

  describe("Transfers", function () {
    it("transfers tokens and emits Transfer", async function () {
      const { token, owner, alice, unit } = await loadFixture(deployFixture);
      await expect(token.transfer(alice.address, 250n * unit))
        .to.emit(token, "Transfer")
        .withArgs(owner.address, alice.address, 250n * unit);
      expect(await token.balanceOf(alice.address)).to.equal(250n * unit);
    });

    it("updates both balances on transfer between users", async function () {
      const { token, alice, bob, unit } = await loadFixture(deployFixture);
      await token.transfer(alice.address, 100n * unit);
      await expect(token.connect(alice).transfer(bob.address, 40n * unit)).to.changeTokenBalances(
        token,
        [alice, bob],
        [-40n * unit, 40n * unit]
      );
    });

    it("rejects transfers larger than the balance", async function () {
      const { token, alice, bob, unit } = await loadFixture(deployFixture);
      await expect(token.connect(alice).transfer(bob.address, 1n * unit))
        .to.be.revertedWithCustomError(token, "ERC20InsufficientBalance")
        .withArgs(alice.address, 0n, 1n * unit);
    });

    it("supports approve and transferFrom", async function () {
      const { token, owner, alice, bob, unit } = await loadFixture(deployFixture);
      await token.approve(alice.address, 10n * unit);
      await token.connect(alice).transferFrom(owner.address, bob.address, 10n * unit);
      expect(await token.balanceOf(bob.address)).to.equal(10n * unit);
      expect(await token.allowance(owner.address, alice.address)).to.equal(0n);
    });
  });

  describe("Minting", function () {
    it("lets the owner mint and increases total supply", async function () {
      const { token, alice, unit } = await loadFixture(deployFixture);
      const before = await token.totalSupply();
      await expect(token.mint(alice.address, 500n * unit))
        .to.emit(token, "TokensMinted")
        .withArgs(alice.address, 500n * unit);
      expect(await token.totalSupply()).to.equal(before + 500n * unit);
      expect(await token.balanceOf(alice.address)).to.equal(500n * unit);
    });

    it("rejects minting by non-owners", async function () {
      const { token, alice, unit } = await loadFixture(deployFixture);
      await expect(token.connect(alice).mint(alice.address, 1n * unit))
        .to.be.revertedWithCustomError(token, "OwnableUnauthorizedAccount")
        .withArgs(alice.address);
    });

    it("blocks the previous owner from minting after ownership transfer", async function () {
      const { token, owner, alice, unit } = await loadFixture(deployFixture);
      await token.transferOwnership(alice.address);
      await expect(token.mint(owner.address, 1n * unit)).to.be.revertedWithCustomError(token, "OwnableUnauthorizedAccount");
      await token.connect(alice).mint(alice.address, 1n * unit);
      expect(await token.balanceOf(alice.address)).to.equal(1n * unit);
    });
  });
});
