"""Isolated development-network integration; no public network or real assets."""
import asyncio
from pathlib import Path
import tempfile
import unittest

from sumuww.block import GENESIS_TIME
from sumuww.chain import Chain
from sumuww.errors import StorageError
from sumuww.keystore import create_wallet, load_wallet, WalletFormatError
from sumuww.peer import PeerNode
from sumuww.primitives import COIN
from sumuww.profiles import OBSERVATORY_LAB
from sumuww.rpc import RpcServer
from sumuww.transaction import Transaction, TxInput, TxOutput
from sumuww.wallet import sign_p2wpkh

class Integration(unittest.IsolatedAsyncioTestCase):
    async def test_wallet_mining_transfer_relay_rpc_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            password="temporary local lab test password only"
            alice=create_wallet(root/'alice.json',password,network=OBSERVATORY_LAB)
            bob=create_wallet(root/'bob.json',password,network=OBSERVATORY_LAB)
            alice=load_wallet(root/'alice.json',password,network=OBSERVATORY_LAB)
            self.assertTrue(alice.address.startswith("obslab1"))
            with self.assertRaises(WalletFormatError):
                load_wallet(root/'alice.json',password,network="regtest")
            opts=dict(network=OBSERVATORY_LAB,clock=lambda:GENESIS_TIME+10000,poll_interval=.1,timeout=4)
            source=PeerNode(root/'a.sqlite',**opts)
            target=PeerNode(root/'b.sqlite',**opts)
            rpc=RpcServer(lambda:source,"a"*64,port=0)
            try:
                self.assertFalse(source.allow_internet)
                self.assertFalse(source.allow_lan)
                self.assertFalse(source.discover_peers)
                blocks=source.chain.mine(alice.script_pubkey,100)
                initial=blocks[0].transactions[0]
                fee=100000
                tx=Transaction(2,(TxInput(initial.txid(),0),),
                    (TxOutput(3*COIN,bob.script_pubkey),TxOutput(47*COIN-fee,alice.script_pubkey)))
                signed=sign_p2wpkh(tx,0,initial.outputs[0],alice)
                source.chain.submit_transaction(signed)
                final=source.chain.mine(alice.script_pubkey)[0]
                self.assertEqual(source.chain.balance(bob.script_pubkey),3*COIN)
                await source.start()
                await target.start()
                await target.connect(*source.address)
                async with asyncio.timeout(40):
                    while target.chain.tip_hash!=final.block_hash():await asyncio.sleep(.1)
                self.assertEqual(target.chain.balance(bob.script_pubkey),3*COIN)
                info=rpc.call("getblockchaininfo")
                self.assertEqual(info["height"],101)
                self.assertEqual(info["profile"],OBSERVATORY_LAB.profile_id)
                self.assertEqual(rpc.call("getblockhash",[0]),"493b5706109845b43dfb76db44152a436898c511c8d7be178acceeea7d3334be")
            finally:
                await asyncio.gather(source.stop(),target.stop(),return_exceptions=True)
            with Chain(root/'a.sqlite',network=OBSERVATORY_LAB,clock=lambda:GENESIS_TIME+10000) as reopened:
                self.assertEqual(reopened.balance(bob.script_pubkey),3*COIN)
                self.assertEqual(reopened.info()["height"],101)
            with self.assertRaises(StorageError):
                Chain(root/'a.sqlite',network="regtest").close()

    async def test_external_config_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            for option in ({"allow_internet":True},{"allow_lan":True},{"host":"0.0.0.0"},{"peers":(("8.8.8.8",1234),)}):
                with self.subTest(option=option),self.assertRaises(ValueError):
                    PeerNode(Path(directory)/"rejected.sqlite",network=OBSERVATORY_LAB,**option)
                self.assertFalse((Path(directory)/"rejected.sqlite").exists())

if __name__=="__main__":unittest.main()
