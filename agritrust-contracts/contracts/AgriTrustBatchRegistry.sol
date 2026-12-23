// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/**
 * @title AgriTrustBatchRegistry
 * @dev Decentralized registry for agricultural produce batches, quality grades, and supply chain traceability.
 * Stores only metadata identifiers (batch ID, IPFS CID, quality grade, timestamps); no images are stored on-chain.
 */
contract AgriTrustBatchRegistry {
    address public owner;

    enum BatchStatus {
        Registered,   // 0: Created by farmer with ML quality grade & IPFS CID
        InTransit,    // 1: Picked up by logistics / in transit
        Delivered,    // 2: Arrived at distribution center or buyer hub
        Purchased,    // 3: Purchased and accepted by buyer
        Cancelled     // 4: Recalled, damaged, or cancelled
    }

    struct Batch {
        string batchId;
        string cropType;       // e.g. "Tomato"
        string ipfsCid;        // IPFS Content Identifier of crop image & verification certificate
        string qualityGrade;   // e.g. "A", "B", "C"
        address farmer;        // Blockchain address of the farmer
        BatchStatus status;    // Current supply-chain status
        uint256 registeredAt;  // Block timestamp of registration
        uint256 updatedAt;     // Block timestamp of last status transition
        bool exists;           // Flag to prevent duplicate registrations
    }

    // Mapping from batchId to Batch metadata
    mapping(string => Batch) private _batches;

    // Ordered list of batch IDs for enumeration
    string[] private _batchIds;

    // Authorized supply-chain actors (e.g. logistics providers, quality inspectors, admin)
    mapping(address => bool) public authorizedUpdaters;

    // Events
    event BatchRegistered(
        string indexed batchId,
        string cropType,
        string ipfsCid,
        string qualityGrade,
        address indexed farmer,
        uint256 timestamp
    );

    event BatchStatusUpdated(
        string indexed batchId,
        BatchStatus indexed previousStatus,
        BatchStatus indexed newStatus,
        address updatedBy,
        uint256 timestamp
    );

    event UpdaterAuthorizationUpdated(address indexed updater, bool isAuthorized);
    event OwnershipTransferred(address indexed previousOwner, address indexed newOwner);

    modifier onlyOwner() {
        require(msg.sender == owner, "AgriTrust: caller is not the owner");
        _;
    }

    constructor() {
        owner = msg.sender;
        authorizedUpdaters[msg.sender] = true;
        emit OwnershipTransferred(address(0), msg.sender);
        emit UpdaterAuthorizationUpdated(msg.sender, true);
    }

    /**
     * @notice Registers a new produce batch with its IPFS CID and quality grade.
     * @param batchId Unique identifier for the batch (e.g. "TOM-2026-001")
     * @param ipfsCid IPFS hash pointing to off-chain image and inspection metadata
     * @param qualityGrade Quality grade assigned by ML inference (e.g. "A", "B", "C")
     * @param farmer Address of the farmer owning this batch
     */
    function registerBatch(
        string calldata batchId,
        string calldata cropType,
        string calldata ipfsCid,
        string calldata qualityGrade,
        address farmer
    ) external {
        require(bytes(batchId).length > 0, "AgriTrust: batchId cannot be empty");
        require(bytes(cropType).length > 0, "AgriTrust: cropType cannot be empty");
        require(bytes(ipfsCid).length > 0, "AgriTrust: ipfsCid cannot be empty");
        require(bytes(qualityGrade).length > 0, "AgriTrust: qualityGrade cannot be empty");
        require(farmer != address(0), "AgriTrust: invalid farmer address");
        require(!_batches[batchId].exists, "AgriTrust: batch already registered");

        // Only the owner, an authorized updater, or the farmer themselves can register
        require(
            msg.sender == owner || msg.sender == farmer || authorizedUpdaters[msg.sender],
            "AgriTrust: unauthorized to register batch"
        );

        _batches[batchId] = Batch({
            batchId: batchId,
            cropType: cropType,
            ipfsCid: ipfsCid,
            qualityGrade: qualityGrade,
            farmer: farmer,
            status: BatchStatus.Registered,
            registeredAt: block.timestamp,
            updatedAt: block.timestamp,
            exists: true
        });

        _batchIds.push(batchId);

        emit BatchRegistered(batchId, cropType, ipfsCid, qualityGrade, farmer, block.timestamp);
    }

    /**
     * @notice Updates the supply-chain status of an existing batch.
     * @param batchId The unique batch identifier
     * @param newStatus The new status to transition to
     */
    function updateBatchStatus(string calldata batchId, BatchStatus newStatus) external {
        require(_batches[batchId].exists, "AgriTrust: batch does not exist");

        // Only the contract owner, the original farmer, or an authorized updater can update status
        require(
            msg.sender == owner || 
            msg.sender == _batches[batchId].farmer || 
            authorizedUpdaters[msg.sender],
            "AgriTrust: unauthorized to update status"
        );

        Batch storage batch = _batches[batchId];
        BatchStatus oldStatus = batch.status;
        require(oldStatus != newStatus, "AgriTrust: status is already set to this value");

        batch.status = newStatus;
        batch.updatedAt = block.timestamp;

        emit BatchStatusUpdated(batchId, oldStatus, newStatus, msg.sender, block.timestamp);
    }

    /**
     * @notice Grants or revokes supply-chain status update permissions for an address.
     * @param updater The address to authorize or deauthorize
     * @param isAuthorized Boolean indicating authorized status
     */
    function setAuthorizedUpdater(address updater, bool isAuthorized) external onlyOwner {
        require(updater != address(0), "AgriTrust: invalid updater address");
        authorizedUpdaters[updater] = isAuthorized;
        emit UpdaterAuthorizationUpdated(updater, isAuthorized);
    }

    /**
     * @notice Transfers ownership of the registry to a new address.
     * @param newOwner Address of the new contract owner
     */
    function transferOwnership(address newOwner) external onlyOwner {
        require(newOwner != address(0), "AgriTrust: new owner cannot be zero address");
        address oldOwner = owner;
        owner = newOwner;
        emit OwnershipTransferred(oldOwner, newOwner);
    }

    /**
     * @notice Checks whether a batch exists in the registry.
     */
    function batchExists(string calldata batchId) external view returns (bool) {
        return _batches[batchId].exists;
    }

    /**
     * @notice Returns total number of registered batches.
     */
    function getTotalBatches() external view returns (uint256) {
        return _batchIds.length;
    }

    /**
     * @notice Retrieves batch details by batch ID.
     */
    function getBatch(string calldata batchId)
        external
        view
        returns (
            string memory id,
            string memory cropType,
            string memory ipfsCid,
            string memory qualityGrade,
            address farmer,
            BatchStatus status,
            uint256 registeredAt,
            uint256 updatedAt
        )
    {
        require(_batches[batchId].exists, "AgriTrust: batch does not exist");
        Batch storage b = _batches[batchId];
        return (
            b.batchId,
            b.cropType,
            b.ipfsCid,
            b.qualityGrade,
            b.farmer,
            b.status,
            b.registeredAt,
            b.updatedAt
        );
    }

    /**
     * @notice Verifies batch authenticity without reverting if absent.
     */
    function verifyBatch(string calldata batchId)
        external
        view
        returns (
            bool verified,
            address farmer,
            string memory cropType,
            string memory qualityGrade,
            string memory ipfsCid,
            BatchStatus status,
            uint256 registeredAt,
            uint256 updatedAt
        )
    {
        Batch storage b = _batches[batchId];
        if (!b.exists) {
            return (false, address(0), "", "", "", BatchStatus.Registered, 0, 0);
        }
        return (true, b.farmer, b.cropType, b.qualityGrade, b.ipfsCid, b.status, b.registeredAt, b.updatedAt);
    }
}
