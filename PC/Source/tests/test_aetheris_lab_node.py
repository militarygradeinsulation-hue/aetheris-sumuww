"""Integration tests: require full audited upstream node dependencies."""
import asyncio
from pathlib import Path
import tempfile
import unittest

from sumuww.block import GENESIS_TIME
from sumuww.peer import PeerNode
from sumuww.profiles import AETHERIS_LAB


class AetherisLabNodeTests(unittest.IsolatedAsyncioTestCase):
    async def test_reject_external_configuration_before_db_creation(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / 'test.sqlite'
            for options in ({'allow_internet': True}, {'allow_lan': True},
                            {'host': '0.0.0.0'}, {'peers': (('8.8.8.8', 1234),)},
                            {'privacy': {'mode': 'tor', 'port': 9050}}):
                with self.subTest(options=options), self.assertRaises(ValueError):
                    PeerNode(database, network=AETHERIS_LAB, **options)
                self.assertFalse(database.exists())

    async def test_two_local_nodes_relay_test_block(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            nodes = []
            try:
                for name in ('a', 'b'):
                    nodes.append(PeerNode(root / (name + '.sqlite'), network=AETHERIS_LAB,
                                          poll_interval=.1, timeout=2,
                                          clock=lambda: GENESIS_TIME + 1000))
                source, target = nodes
                self.assertFalse(source.allow_internet)
                self.assertFalse(source.allow_lan)
                self.assertFalse(source.discover_peers)
                block = source.chain.make_block(b'\x00\x14' + bytes(range(20)),
                                                timestamp=GENESIS_TIME + 1)
                source.chain.accept_block(block)
                await source.start()
                await target.start()
                await target.connect(*source.address)
                async with asyncio.timeout(10):
                    while target.chain.tip_hash != block.block_hash():
                        await asyncio.sleep(.05)
                self.assertEqual(target.chain.tip_hash, source.chain.tip_hash)
            finally:
                await asyncio.gather(*(node.stop() for node in nodes), return_exceptions=True)


if __name__ == '__main__':
    unittest.main()
