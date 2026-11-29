// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";

/**
 * @title TransactionRegistry
 * @notice Anchors verification data for TrustChain simulation-ledger
 *         transactions on an Ethereum-compatible chain, so anyone can check
 *         that a transaction hash existed with a given sender, receiver,
 *         amount and status. Only public data is stored: never keys or notes.
 */
contract TransactionRegistry is AccessControl {
    bytes32 public constant REGISTRAR_ROLE = keccak256("REGISTRAR_ROLE");

    enum Status {
        Pending,
        Confirmed,
        Failed
    }

    struct Record {
        bytes32 txHash;
        string sender; // TrustChain simulation address (MYC...)
        string receiver; // TrustChain simulation address (MYC...)
        uint256 amount; // amount in 1e-8 MYC units (simulation ledger precision)
        uint64 timestamp; // transaction time (unix seconds) on the simulation ledger
        Status status;
        address registeredBy;
        uint64 registeredAt; // block timestamp of registration
    }

    mapping(bytes32 => Record) private _records;
    mapping(bytes32 => bool) private _exists;
    bytes32[] private _hashes;

    event TransactionRegistered(
        bytes32 indexed txHash,
        string sender,
        string receiver,
        uint256 amount,
        uint64 timestamp,
        Status status,
        address indexed registeredBy
    );
    event TransactionStatusUpdated(bytes32 indexed txHash, Status previousStatus, Status newStatus, address indexed updatedBy);

    error DuplicateTransaction(bytes32 txHash);
    error UnknownTransaction(bytes32 txHash);
    error InvalidRecord(string reason);
    error StatusIsFinal(bytes32 txHash, Status current);

    constructor(address admin) {
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
        _grantRole(REGISTRAR_ROLE, admin);
    }

    function registerTransaction(
        bytes32 txHash,
        string calldata sender,
        string calldata receiver,
        uint256 amount,
        uint64 timestamp,
        Status status
    ) external onlyRole(REGISTRAR_ROLE) {
        if (txHash == bytes32(0)) revert InvalidRecord("empty hash");
        if (bytes(sender).length == 0 || bytes(receiver).length == 0) revert InvalidRecord("empty address");
        if (amount == 0) revert InvalidRecord("zero amount");
        if (_exists[txHash]) revert DuplicateTransaction(txHash);

        _exists[txHash] = true;
        _hashes.push(txHash);
        _records[txHash] = Record({
            txHash: txHash,
            sender: sender,
            receiver: receiver,
            amount: amount,
            timestamp: timestamp,
            status: status,
            registeredBy: msg.sender,
            registeredAt: uint64(block.timestamp)
        });
        emit TransactionRegistered(txHash, sender, receiver, amount, timestamp, status, msg.sender);
    }

    /// @notice Move a Pending record to Confirmed or Failed. Final statuses cannot change.
    function updateStatus(bytes32 txHash, Status newStatus) external onlyRole(REGISTRAR_ROLE) {
        if (!_exists[txHash]) revert UnknownTransaction(txHash);
        Record storage record = _records[txHash];
        if (record.status != Status.Pending) revert StatusIsFinal(txHash, record.status);
        if (newStatus == Status.Pending) revert InvalidRecord("status unchanged");
        Status previous = record.status;
        record.status = newStatus;
        emit TransactionStatusUpdated(txHash, previous, newStatus, msg.sender);
    }

    function exists(bytes32 txHash) external view returns (bool) {
        return _exists[txHash];
    }

    function getTransaction(bytes32 txHash) external view returns (Record memory) {
        if (!_exists[txHash]) revert UnknownTransaction(txHash);
        return _records[txHash];
    }

    function totalRecords() external view returns (uint256) {
        return _hashes.length;
    }

    function hashAt(uint256 index) external view returns (bytes32) {
        return _hashes[index];
    }
}
