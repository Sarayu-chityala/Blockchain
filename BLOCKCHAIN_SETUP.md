# Blockchain Integration Setup Guide

This guide will help you set up blockchain functionality for the complaint system using Ganache.

## Prerequisites

1. **Install Ganache**: Download and install Ganache from [trufflesuite.com](https://trufflesuite.com/ganache/)
2. **Python Web3**: Install Web3.py library
3. **Node.js** (optional): For compiling smart contracts

## Step 1: Install Dependencies

```bash
pip install web3==6.15.1
```

## Step 2: Start Ganache

1. Open Ganache
2. Create a new workspace or use Quickstart
3. Note the RPC URL (default: http://127.0.0.1:7545)
4. Copy a private key from one of the accounts

## Step 3: Configure Environment

Add these variables to your `.env` file:

```env
# Blockchain Configuration
GANACHE_URL=http://127.0.0.1:7545
PRIVATE_KEY=your-ganache-private-key-here
CONTRACT_ADDRESS=your-deployed-contract-address-here
```

## Step 4: Deploy Smart Contract

### Option A: Using the deployment script (Simplified)

```bash
python deploy_contract.py
```

**Note**: This script uses a placeholder bytecode. For production, you need to compile the Solidity contract.

### Option B: Manual deployment with compiled contract

1. Compile the smart contract:
```bash
# Install Solidity compiler
npm install -g solc

# Compile the contract
solc --bin --abi contracts/ComplaintRegistry.sol -o contracts/
```

2. Update the deployment script with the actual bytecode
3. Run the deployment script

## Step 5: Update Database

The database schema has been updated to include blockchain transaction hashes:

```sql
ALTER TABLE complaints ADD COLUMN blockchain_tx_hash TEXT;
```

## Step 6: Test the Integration

1. **Check blockchain status**:
   - Visit: `http://localhost:5000/blockchain/status/page`
   - Or API: `http://localhost:5000/blockchain/status`

2. **Submit a complaint**:
   - The system will automatically store metadata on blockchain
   - Check the console for blockchain transaction logs

3. **Validate complaint**:
   - View any complaint
   - Click "Validate on Blockchain" button

## API Endpoints

### Blockchain Status
- `GET /blockchain/status` - Get blockchain connection status
- `GET /blockchain/status/page` - Blockchain status page
- `GET /blockchain/complaints` - Get total complaints on blockchain

### Validation
- `GET /complaints/<id>/validate` - Validate complaint on blockchain

## Smart Contract Features

The `ComplaintRegistry` contract provides:

- **registerComplaint()**: Store complaint metadata
- **getComplaint()**: Retrieve complaint data
- **getComplaintCount()**: Get total complaints
- **Events**: ComplaintRegistered, ComplaintStatusUpdated

## Troubleshooting

### Common Issues

1. **"Blockchain not connected"**
   - Ensure Ganache is running on port 7545
   - Check GANACHE_URL in .env

2. **"No account configured"**
   - Add PRIVATE_KEY to .env file
   - Use a private key from Ganache accounts

3. **"Smart contract not deployed"**
   - Run deployment script
   - Update CONTRACT_ADDRESS in .env

4. **"Transaction failed"**
   - Check account balance in Ganache
   - Ensure sufficient gas

### Debug Information

Check the console logs for:
- `[BLOCKCHAIN]` messages
- Transaction hashes
- Error messages

## Security Notes

1. **Private Keys**: Never commit private keys to version control
2. **Environment Variables**: Use .env files for sensitive data
3. **Network**: Ganache is for development only
4. **Gas**: Monitor gas usage for production deployments

## Production Considerations

For production deployment:

1. Use a real Ethereum network (Mainnet, Testnets)
2. Implement proper key management
3. Add transaction monitoring
4. Implement gas optimization
5. Add error handling and retry logic
6. Consider using MetaMask for user interactions

## Example Usage

```python
from app.blockchain_service import blockchain_service

# Check connection
if blockchain_service.is_connected():
    # Store complaint
    success, message, tx_hash = blockchain_service.store_complaint_on_blockchain(
        "Street Light Issue",
        "Street light not working on Main St",
        "QmHash123..."
    )
    
    if success:
        print(f"Stored on blockchain: {tx_hash}")
    
    # Validate complaint
    valid, message = blockchain_service.validate_complaint_on_blockchain(
        complaint_id, expected_hash
    )
```

## Next Steps

1. Test the complete flow
2. Add more validation features
3. Implement status updates on blockchain
4. Add transaction history tracking
5. Consider adding user wallet integration
