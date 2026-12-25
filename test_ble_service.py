"""Run the service-specific tests on the Pi with its D-Bus bindings."""
import os
import unittest
from unittest.mock import AsyncMock, Mock, patch
import asyncio

try:
    with patch.dict(os.environ, XDG_RUNTIME_DIR=os.environ.get('XDG_RUNTIME_DIR','/tmp')):
        import ble_keyboard as ble
except ModuleNotFoundError as exc:
    if exc.name != "dbus_fast":
        raise
    ble = None


@unittest.skipUnless(ble, "needs the Pi's dbus_fast")
class BLEService(unittest.IsolatedAsyncioTestCase):
    async def test_new_bluez_owner_requires_registration(self):
        with patch.object(ble, 'bluez_owner', AsyncMock(return_value='new')):
            with self.assertRaisesRegex(RuntimeError,'daemon changed'):
                await ble.maintain_advertising(Mock(),'old',{})

    async def test_advertisement_properties(self):
        quiet = ble.ReconnectAdvertisement()
        self.assertFalse(quiet.Discoverable)
        self.assertFalse(hasattr(quiet,'LocalName'))
        pairing = ble.Advertising()
        self.assertTrue(pairing.Discoverable)
        self.assertEqual(pairing.LocalName, 'Type Whisper Keyboard')

    async def test_previous_host_retry_is_limited(self):
        guard=ble.Destination()
        peers=({'a','b'},{'first':'a','second':'b'})
        with patch.object(ble.hosts,'selected',return_value='b'), patch.object(ble.hosts,'remember',return_value={'a','b'}), patch.object(ble,'peers',AsyncMock(return_value=peers)), patch.object(ble,'call',AsyncMock()) as call:
            for _ in range(2):
                with self.assertRaisesRegex(ValueError,"Switching"):
                    await guard.check(None,'b',True)
            call.assert_awaited_once_with(None,'first','org.bluez.Device1','Disconnect')
            with self.assertRaises(ValueError):
                await guard.check(None,'b',False)

    async def test_target_race(self):
        guard=ble.Destination()
        with patch.object(ble.hosts,'selected',return_value='other'), patch.object(ble,'peers',AsyncMock(return_value=({'a'},{'path':'a'}))):
            with self.assertRaisesRegex(ValueError,'changed'):
                await guard.check(None,'a',True)

    async def test_probe_contention(self):
        gate=ble.KeyboardGate()
        async def probe():
            async with gate.enter(False):
                await asyncio.sleep(.002)
        await asyncio.gather(probe(),probe(),probe())
        async with gate.enter(True):
            with self.assertRaisesRegex(ValueError,"typing"):
                async with gate.enter(True):
                    self.fail("second transmission queued")
        await probe()
