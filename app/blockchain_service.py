import os
from web3 import Web3
from eth_account import Account
from dotenv import load_dotenv

load_dotenv()

class BlockchainService:
    def __init__(self):
        # Ganache configuration
        self.ganache_url = os.getenv("GANACHE_URL", "http://127.0.0.1:7545")
        self.w3 = Web3(Web3.HTTPProvider(self.ganache_url))
        
        print(f"[BLOCKCHAIN] Initialized with Ganache URL: {self.ganache_url}")
        print(f"[BLOCKCHAIN] Is connected: {self.is_connected()}")
        
        # Account configuration
        self.private_key = os.getenv("PRIVATE_KEY", "")
        self.account = None
        
        # Validate and set up account
        if self.private_key:
            try:
                # Remove '0x' prefix if present
                if self.private_key.startswith('0x'):
                    self.private_key = self.private_key[2:]
                
                # Ensure it's a valid hex string
                if len(self.private_key) == 64 and all(c in '0123456789abcdefABCDEF' for c in self.private_key):
                    self.account = Account.from_key(self.private_key)
                    print(f"[BLOCKCHAIN] Account initialized: {self.account.address}")
                else:
                    print(f"[BLOCKCHAIN] Invalid private key format (length: {len(self.private_key)})")
            except Exception as e:
                print(f"[BLOCKCHAIN] Error setting up account: {e}")
                self.account = None
        else:
            print("[BLOCKCHAIN] No PRIVATE_KEY in environment")
    
    def is_connected(self) -> bool:
        """Check if connected to blockchain"""
        return self.w3.is_connected()
    
    def get_account_balance(self) -> float:
        """Get account balance in ETH"""
        if not self.account:
            return 0.0
        try:
            balance_wei = self.w3.eth.get_balance(self.account.address)
            return self.w3.from_wei(balance_wei, 'ether')
        except:
            return 0.0
    
    def store_complaint_transaction(self, title: str, description: str, ipfs_hash: str):
        """
        Store complaint as a simple transaction on blockchain
        Returns: (success, transaction_hash)
        """
        if not self.is_connected():
            print("[BLOCKCHAIN] Cannot store transaction - not connected to blockchain")
            return False, "Blockchain not connected"
        
        if not self.account:
            print("[BLOCKCHAIN] Cannot store transaction - no account configured")
            return False, "No account configured or invalid private key"
        
        try:
            print(f"[BLOCKCHAIN] Building transaction for: {title[:30]}...")
            # Create a simple transaction with complaint data in the data field
            nonce = self.w3.eth.get_transaction_count(self.account.address)
            print(f"[BLOCKCHAIN] Nonce: {nonce}")
            
            # Convert complaint data to bytes for transaction data (limit size)
            complaint_data = f"Complaint: {title[:50]} | IPFS: {ipfs_hash[:20]}"
            data = complaint_data.encode('utf-8')
            
            gas_price = self.w3.eth.gas_price
            print(f"[BLOCKCHAIN] Gas price: {self.w3.from_wei(gas_price, 'gwei')} Gwei")
            
            # Build transaction
            transaction = {
                'to': self.account.address,  # Send to self (simple storage)
                'value': 0,  # No ETH transfer
                'gas': 100000,
                'gasPrice': gas_price,
                'nonce': nonce,
                'data': data
            }
            print(f"[BLOCKCHAIN] Transaction built: {transaction}")
            
            # Sign transaction
            signed_txn = self.w3.eth.account.sign_transaction(transaction, self.private_key)
            print(f"[BLOCKCHAIN] Transaction signed")
            
            # Send transaction (handle different Web3.py versions)
            try:
                tx_hash = self.w3.eth.send_raw_transaction(signed_txn.rawTransaction)
            except AttributeError:
                # For newer versions of Web3.py
                tx_hash = self.w3.eth.send_raw_transaction(signed_txn.raw_transaction)
            
            print(f"[BLOCKCHAIN] Transaction sent, hash: {tx_hash.hex()}")
            
            # Wait for transaction receipt
            tx_receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash)
            print(f"[BLOCKCHAIN] Transaction confirmed, block: {tx_receipt.blockNumber}")
            
            return True, tx_hash.hex()
            
        except Exception as e:
            print(f"[BLOCKCHAIN] Error storing transaction: {e}")
            import traceback
            traceback.print_exc()
            return False, str(e)

# Global instance
blockchain_service = BlockchainService()