// Deploys MyCoin and TransactionRegistry with Hardhat.
//   npx hardhat run scripts/deploy.js --network ganache
// Writes deployments/<network>.json and prints the .env lines for the backend.
// (Alternative: `python manage.py deploy_contracts` deploys the same artifacts with Web3.py.)
const fs = require("fs");
const path = require("path");
const hre = require("hardhat");

async function main() {
  const { ethers, network } = hre;
  const [deployer] = await ethers.getSigners();
  const chain = await ethers.provider.getNetwork();
  const initialSupply = BigInt(process.env.MYCOIN_INITIAL_SUPPLY || "1000000");

  console.log(`Network: ${network.name} (chain id ${chain.chainId})`);
  console.log(`Deployer: ${deployer.address}`);

  const MyCoin = await ethers.getContractFactory("MyCoin");
  const token = await MyCoin.deploy(initialSupply, deployer.address);
  const tokenReceipt = await token.deploymentTransaction().wait();
  await token.waitForDeployment();
  console.log(`MyCoin deployed at ${await token.getAddress()} (block ${tokenReceipt.blockNumber})`);

  const Registry = await ethers.getContractFactory("TransactionRegistry");
  const registry = await Registry.deploy(deployer.address);
  const registryReceipt = await registry.deploymentTransaction().wait();
  await registry.waitForDeployment();
  console.log(`TransactionRegistry deployed at ${await registry.getAddress()} (block ${registryReceipt.blockNumber})`);

  const deployment = {
    network: network.name,
    chainId: Number(chain.chainId),
    deployer: deployer.address,
    deployedAt: new Date().toISOString(),
    contracts: {
      MyCoin: { address: await token.getAddress(), txHash: tokenReceipt.hash, blockNumber: tokenReceipt.blockNumber },
      TransactionRegistry: {
        address: await registry.getAddress(),
        txHash: registryReceipt.hash,
        blockNumber: registryReceipt.blockNumber,
      },
    },
  };
  const dir = path.join(__dirname, "..", "deployments");
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, `${network.name}.json`), JSON.stringify(deployment, null, 2));

  console.log("\nAdd these lines to backend/.env, then restart Django:");
  console.log(`MYCOIN_CONTRACT_ADDRESS=${deployment.contracts.MyCoin.address}`);
  console.log(`REGISTRY_CONTRACT_ADDRESS=${deployment.contracts.TransactionRegistry.address}`);
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
