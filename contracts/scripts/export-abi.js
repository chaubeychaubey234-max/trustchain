// Copies compiled ABI + bytecode into the Django backend so Web3.py can load
// and deploy the contracts. Run after `npx hardhat compile` (npm run compile does both).
const fs = require("fs");
const path = require("path");

const CONTRACTS = ["MyCoin", "TransactionRegistry"];
const outDir = path.join(__dirname, "..", "..", "backend", "smartcontracts", "artifacts");
fs.mkdirSync(outDir, { recursive: true });

for (const name of CONTRACTS) {
  const artifactPath = path.join(__dirname, "..", "artifacts", "contracts", `${name}.sol`, `${name}.json`);
  if (!fs.existsSync(artifactPath)) {
    console.error(`Missing ${artifactPath}. Run "npx hardhat compile" first.`);
    process.exit(1);
  }
  const artifact = JSON.parse(fs.readFileSync(artifactPath, "utf8"));
  const out = {
    contractName: artifact.contractName,
    sourceName: artifact.sourceName,
    compiler: "solc 0.8.24 (optimizer 200 runs, evm paris)",
    abi: artifact.abi,
    bytecode: artifact.bytecode,
  };
  fs.writeFileSync(path.join(outDir, `${name}.json`), JSON.stringify(out, null, 2));
  console.log(`Exported ${name} -> backend/smartcontracts/artifacts/${name}.json`);
}
