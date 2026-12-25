"""Time-limited Bluetooth Just Works pairing. Selection is always separate."""
import asyncio
import threading
import time

from keyboard_hosts import BLUETOOTH_NAME


class Pairing:
    def __init__(self):
        self.active = self.stop = False
        self.note = ""

    def status(self):
        return dict(active=self.active, note=self.note)

    def start(self):
        self.active = True
        self.stop = False
        self.note = "Opening pairing…"
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        try:
            asyncio.run(self.session())
        except Exception as exc:
            print("Pairing failed:", type(exc).__name__, flush=True)
            self.note = "Pairing unavailable. Check Bluetooth and try again."
        finally:
            self.active = False

    async def session(self):
        from ble_keyboard import call, HCI, BusType, MessageBus, Variant, ServiceInterface, method, DBusError
        owner = self
        deadline = time.monotonic()+90
        path = "/typewhisperer/pairing"
        manager = "org.bluez.AgentManager1"

        class Agent(ServiceInterface):
            def __init__(self):
                super().__init__("org.bluez.Agent1")
                self.candidate = None

            @method()
            def Release(self):
                owner.stop = True

            @method()
            def Cancel(self):
                owner.stop = True

            @method()
            def RequestAuthorization(self, device:'o'):
                if (owner.stop or time.monotonic() >= deadline or
                        not device.startswith(HCI + "/dev_") or
                        self.candidate not in (None, device)):
                    raise DBusError("org.bluez.Error.Rejected", "Pairing closed")
                self.candidate = device

        bus = await MessageBus(bus_type=BusType.SYSTEM).connect()

        async def pairable(value):
            await call(bus,HCI,"org.freedesktop.DBus.Properties","Set","ssv",
                       ["org.bluez.Adapter1","Pairable",Variant("b",value)])

        async def bonds():
            objects, = await call(bus, "/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")
            return {props["Address"].value for p, obj in objects.items()
                    if p.startswith(HCI + "/dev_") and (props := obj.get("org.bluez.Device1"))
                    and props["Paired"].value}

        try:
            before = await bonds()
            bus.export(path,Agent())
            await call(bus,"/org/bluez",manager,"RegisterAgent","os",[path,"NoInputNoOutput"])
            await call(bus,"/org/bluez",manager,"RequestDefaultAgent","o",[path])
            await call(bus,HCI,"org.freedesktop.DBus.Properties","Set","ssv",
                       ["org.bluez.Adapter1","PairableTimeout",Variant("u",90)])
            await pairable(True)
            self.note = f"Choose {BLUETOOTH_NAME} in Bluetooth settings. No code needed."
            while not self.stop and time.monotonic()<deadline:
                await asyncio.sleep(.4)
                if await bonds() - before:
                    self.note = "Paired. Select your device to start typing."
                    break
            else:
                self.note = "Pairing closed."
        finally:
            try:
                await pairable(False)
            finally:
                bus.disconnect()
