// MetaMask helpers (ethers v6). MetaMask keys never leave MetaMask: the app only
// asks MetaMask to sign, then sends the resulting tx hash to the backend, which
// confirms the transaction from the node's receipt.
import { BrowserProvider, Contract, formatEther, formatUnits, isAddress, parseUnits } from "ethers";

const ERC20_ABI = [
  "function balanceOf(address owner) view returns (uint256)",
  "function transfer(address to, uint256 value) returns (bool)",
  "function decimals() view returns (uint8)",
  "function symbol() view returns (string)",
  // OpenZeppelin v5 custom errors, so ethers can name the reason when a call reverts
  "error ERC20InsufficientBalance(address sender, uint256 balance, uint256 needed)",
  "error ERC20InvalidReceiver(address receiver)",
];

export const hasMetaMask = () => typeof window !== "undefined" && Boolean(window.ethereum);

export async function requestAccount() {
  const accounts = await window.ethereum.request({ method: "eth_requestAccounts" });
  return accounts[0] || null;
}

export async function currentAccount() {
  const accounts = await window.ethereum.request({ method: "eth_accounts" });
  return accounts[0] || null;
}

export async function currentChainId() {
  return parseInt(await window.ethereum.request({ method: "eth_chainId" }), 16);
}

export async function revokeAccess() {
  try {
    await window.ethereum.request({ method: "wallet_revokePermissions", params: [{ eth_accounts: {} }] });
  } catch {
    // Older MetaMask versions cannot revoke programmatically; the app still forgets the account.
  }
}

export async function switchToChain(chainId, rpcUrl) {
  const hexId = "0x" + Number(chainId).toString(16);
  try {
    await window.ethereum.request({ method: "wallet_switchEthereumChain", params: [{ chainId: hexId }] });
  } catch (error) {
    if (error.code !== 4902) throw error;
    await window.ethereum.request({
      method: "wallet_addEthereumChain",
      params: [
        {
          chainId: hexId,
          chainName: "Ganache (TrustChain local)",
          rpcUrls: [rpcUrl],
          nativeCurrency: { name: "Ether", symbol: "ETH", decimals: 18 },
        },
      ],
    });
  }
}

export async function ethBalance(account) {
  const provider = new BrowserProvider(window.ethereum);
  return formatEther(await provider.getBalance(account));
}

export async function tokenBalance(tokenAddress, account) {
  const provider = new BrowserProvider(window.ethereum);
  const token = new Contract(tokenAddress, ERC20_ABI, provider);
  const [raw, decimals] = await Promise.all([token.balanceOf(account), token.decimals()]);
  return formatUnits(raw, decimals);
}

/** Ask MetaMask to sign an ERC-20 transfer. Resolves with the tx hash as soon as it is broadcast. */
export async function sendTokenTransfer(tokenAddress, to, amount) {
  if (!isAddress(to)) throw new Error("Recipient must be a valid Ethereum address.");
  const provider = new BrowserProvider(window.ethereum);
  const signer = await provider.getSigner();
  const token = new Contract(tokenAddress, ERC20_ABI, signer);
  const tx = await token.transfer(to, parseUnits(String(amount), 18));
  return tx.hash;
}

export async function watchToken(address) {
  return window.ethereum.request({
    method: "wallet_watchAsset",
    params: { type: "ERC20", options: { address, symbol: "MYC", decimals: 18 } },
  });
}

export function metaMaskError(error) {
  const code = error?.code ?? error?.info?.error?.code;
  const text = `${error?.shortMessage || ""} ${error?.message || ""} ${error?.info?.error?.message || ""}`;
  if (code === 4001 || code === "ACTION_REJECTED") return "You rejected the request in MetaMask. Nothing was sent.";
  if (code === -32002) return "MetaMask already has a pending request. Open the extension to continue.";
  if (code === "INSUFFICIENT_FUNDS" || /insufficient funds|enough funds/i.test(text)) {
    return "This account does not have enough ETH to pay for gas. Import a funded Ganache account into MetaMask.";
  }
  const revert = error?.revert?.name;
  if (revert === "ERC20InsufficientBalance") return "This account does not hold enough MYC tokens for that transfer.";
  if (revert === "ERC20InvalidReceiver") return "That recipient address cannot receive tokens.";
  if (revert) return `The contract rejected the transaction (${revert}).`;
  if (code === "CALL_EXCEPTION") return "The contract rejected this transaction.";
  if (code === "NETWORK_ERROR" || /could not coalesce|failed to fetch/i.test(text)) return "MetaMask cannot reach the network. Is Ganache running?";
  return error?.shortMessage || error?.info?.error?.message || error?.message || "MetaMask request failed.";
}

export { isAddress };
