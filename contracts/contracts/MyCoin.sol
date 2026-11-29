// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {ERC20} from "@openzeppelin/contracts/token/ERC20/ERC20.sol";
import {Ownable} from "@openzeppelin/contracts/access/Ownable.sol";

/**
 * @title MyCoin (MYC) - educational ERC-20 token for TrustChain
 * @notice Test token for a local Ganache network only. It has no monetary value.
 *         This token is separate from the MyCoin balances on TrustChain's
 *         Python simulation ledger.
 */
contract MyCoin is ERC20, Ownable {
    event TokensMinted(address indexed to, uint256 amount);

    /**
     * @param initialSupply Whole tokens minted to `initialOwner` (scaled by 10**decimals()).
     * @param initialOwner  Account allowed to mint new tokens.
     */
    constructor(uint256 initialSupply, address initialOwner) ERC20("MyCoin", "MYC") Ownable(initialOwner) {
        _mint(initialOwner, initialSupply * 10 ** decimals());
    }

    /// @notice Mint new tokens. Only the owner can call this.
    /// @param amount Amount in the smallest unit (18 decimals).
    function mint(address to, uint256 amount) external onlyOwner {
        _mint(to, amount);
        emit TokensMinted(to, amount);
    }
}
