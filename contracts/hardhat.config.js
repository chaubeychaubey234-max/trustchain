require("@nomicfoundation/hardhat-toolbox");
const path = require("path");
const { subtask } = require("hardhat/config");
const { TASK_COMPILE_SOLIDITY_GET_SOLC_BUILD } = require("hardhat/builtin-tasks/task-names");

const SOLC_VERSION = "0.8.24";

// Compile with the solc-js compiler from node_modules (installed by `npm install`)
// so compilation works offline and never needs to download a compiler.
subtask(TASK_COMPILE_SOLIDITY_GET_SOLC_BUILD, async (args, hre, runSuper) => {
  if (args.solcVersion === SOLC_VERSION) {
    return {
      compilerPath: path.join(__dirname, "node_modules", "solc", "soljson.js"),
      isSolcJs: true,
      version: SOLC_VERSION,
      longVersion: require("solc/package.json").version + "+commit.e11b9ed9",
    };
  }
  return runSuper();
});

/** @type import('hardhat/config').HardhatUserConfig */
module.exports = {
  solidity: {
    version: SOLC_VERSION,
    settings: {
      optimizer: { enabled: true, runs: 200 },
      // "paris" avoids PUSH0 so the bytecode runs on every Ganache version.
      evmVersion: "paris",
    },
  },
  networks: {
    // Ganache CLI: `npm run ganache` (port 8545, chain id 1337)
    ganache: {
      url: process.env.GANACHE_RPC_URL || "http://127.0.0.1:8545",
      chainId: 1337,
    },
    // Ganache desktop app (default port 7545)
    ganacheGui: {
      url: process.env.GANACHE_GUI_RPC_URL || "http://127.0.0.1:7545",
      chainId: 1337,
    },
  },
};
