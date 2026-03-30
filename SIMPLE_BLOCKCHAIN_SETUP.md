# Simple Blockchain Integration Setup

This is a simplified blockchain integration that just stores complaint transactions on Ganache.

## Quick Setup

### 1. Install Ganache
- Download and install Ganache from [trufflesuite.com](https://trufflesuite.com/ganache/)
- Start Ganache (use Quickstart)
- Note the RPC URL: `http://127.0.0.1:7545`

### 2. Install Web3
```bash
pip install web3
```

### 3. Configure Environment
Add to your `.env` file:
```env
GANACHE_URL=http://127.0.0.1:7545
PRIVATE_KEY=your-ganache-private-key-here
```

**To get private key:**
1. Open Ganache
2. Click on any account
3. Copy the private key (it should be 64 characters long)
4. Add it to your `.env` file

**Private key format:**
- Should be 64 characters long
- Only contains letters a-f and numbers 0-9
- Example: `a1b2c3d4e5f6789012345678901234567890123456789012345678901234567890`
- Can have `0x` prefix or not (both work)

### 4. Test the Integration

1. **Start your Flask app**
2. **Submit a complaint** - it will automatically store a transaction on blockchain
3. **Check the console** for blockchain transaction logs
4. **View complaint** - you'll see the transaction hash

## How It Works

1. **Complaint Submission**:
   - User submits complaint
   - System stores complaint in database
   - **Creates blockchain transaction** with complaint data
   - **Saves transaction hash** to database

2. **Transaction Storage**:
   - Complaint data is encoded and stored in transaction data field
   - Transaction is sent to blockchain
   - Transaction hash is saved for reference

3. **Viewing**:
   - Complaint view shows the blockchain transaction hash
   - Simple display of transaction reference

## API Endpoint

- `GET /blockchain/status` - Check if blockchain is connected

## What You Get

- ✅ **Immutable Records**: All complaints stored on blockchain
- ✅ **Transaction Hash**: Reference to blockchain transaction
- ✅ **Simple Integration**: No complex smart contracts
- ✅ **College Project Ready**: Easy to understand and demonstrate

## Troubleshooting

**"Non-hexadecimal digit found"**
- Check your private key format in .env
- Private key should be 64 characters (letters a-f, numbers 0-9)
- Remove any extra spaces or characters
- Example: `a1b2c3d4e5f6789012345678901234567890123456789012345678901234567890`

**"Blockchain not connected"**
- Make sure Ganache is running on port 7545
- Check GANACHE_URL in .env file

**"No account configured"**
- Add PRIVATE_KEY to .env
- Use a private key from Ganache accounts
- Make sure private key is valid format

**Transaction fails**
- Check account balance in Ganache (should have 100 ETH)
- Make sure you have enough ETH for gas fees
- Check console for specific error messages

## Example Output

When you submit a complaint, you'll see:
```
[BLOCKCHAIN] Transaction stored: 0x1234abcd...
```

In the complaint view, you'll see:
```
Blockchain TX: 0x1234abcd5678efgh...
```

That's it! Simple blockchain integration for your college project.
