"""BlueZ BLE keyboard peripheral. Pairing is controlled by the dashboard."""
import asyncio
from contextlib import asynccontextmanager
import os
import time
from pathlib import Path

from dbus_fast import BusType, Message, MessageType, Variant, DBusError
from dbus_fast.aio import MessageBus
from dbus_fast.service import ServiceInterface, dbus_property, method
from dbus_fast.constants import PropertyAccess

import keyboard_hosts as hosts
from keyboard_hid import REPORT_MAP, RELEASE, OutputGuard

ROOT = "/typewhisperer"
HCI = "/org/bluez/hci0"
SERVICE = ROOT + "/hid"
ADV = "/keyboard_advertisement"
READ = dbus_property(access=PropertyAccess.READ)
SOCKET = Path(os.environ["XDG_RUNTIME_DIR"]) / "typewhisperer.sock"


def uuid(short):
    return f"0000{short}-0000-1000-8000-00805f9b34fb"


class ReconnectAdvertisement(ServiceInterface):
    def __init__(self):
        super().__init__("org.bluez.LEAdvertisement1")

    @READ
    def Type(self) -> 's':
        return "peripheral"

    @READ
    def ServiceUUIDs(self) -> 'as':
        return [uuid("1812")]

    @READ
    def Appearance(self) -> 'q':
        return 0x03c1

    @READ
    def Discoverable(self) -> 'b':
        return False

    @method()
    def Release(self):
        self.released = True


class Advertising(ReconnectAdvertisement):
    @READ
    def LocalName(self) -> 's':
        return hosts.BLUETOOTH_NAME

    @READ
    def Discoverable(self) -> 'b':
        return True


class HidService(ServiceInterface):
    def __init__(self):
        super().__init__("org.bluez.GattService1")

    @READ
    def UUID(self) -> 's':
        return uuid("1812")

    @READ
    def Primary(self) -> 'b':
        return True


class Characteristic(ServiceInterface):
    def __init__(self, short, flags, value):
        super().__init__("org.bluez.GattCharacteristic1")
        self.short, self.flags, self.value = short, flags.split(), value
        self.subscribed = False
        self.epoch = 0

    @READ
    def UUID(self) -> 's':
        return uuid(self.short)

    @READ
    def Service(self) -> 'o':
        return SERVICE

    @READ
    def Flags(self) -> 'as':
        return self.flags

    @READ
    def Value(self) -> 'ay':
        return self.value

    @READ
    def Notifying(self) -> 'b':
        return self.subscribed

    @method()
    def ReadValue(self, options: 'a{sv}') -> 'ay':
        return self.value[options.get("offset", Variant("q", 0)).value:]

    @method()
    def WriteValue(self, data: 'ay', options: 'a{sv}'):
        if len(data) != 1 or not any("write" in flag for flag in self.flags):
            raise DBusError("org.bluez.Error.NotPermitted", "Invalid keyboard write")
        self.value = bytes(data)

    @method()
    def StartNotify(self):
        self.epoch += 1
        self.subscribed = True
        self.emit_properties_changed({"Notifying": True})
        print("Subscribed:", self.short)

    @method()
    def StopNotify(self):
        self.subscribed = False
        self.emit_properties_changed({"Notifying": False})
        print("Unsubscribed:", self.short)

    def send(self, data):
        self.value = data
        self.emit_properties_changed({"Value": data})


class ReportReference(ServiceInterface):
    def __init__(self, path, kind):
        super().__init__("org.bluez.GattDescriptor1")
        self.path, self.kind = path, kind

    @READ
    def UUID(self) -> 's':
        return uuid("2908")

    @READ
    def Characteristic(self) -> 'o':
        return self.path

    @READ
    def Flags(self) -> 'as':
        return ["read", "encrypt-read"]

    @method()
    def ReadValue(self, options: 'a{sv}') -> 'ay':
        return bytes([1, self.kind])


async def call(bus, path, interface, member, signature="", body=None):
    reply = await bus.call(Message(destination="org.bluez", path=path,
        interface=interface, member=member, signature=signature, body=body or []))
    if reply.message_type == MessageType.ERROR:
        raise RuntimeError(f"{member}: {reply.error_name} {reply.body}")
    return reply.body


async def peers(bus):
    objects, = await call(bus, "/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")
    return hosts.snapshot(objects)


class Destination:
    def __init__(self):
        self.retry = {}
        self.last_target = None

    async def check(self, bus, target, probe):
        paired, connected = await peers(bus)
        if hosts.selected() != target:
            raise ValueError("Destination changed. Try again.")
        if not probe:
            if not hosts.exclusive(connected, target):
                raise ValueError(hosts.waiting_reason(target, paired, connected) or "Connection changed.")
            return
        known = hosts.remember(target, paired)
        if target != self.last_target:
            self.retry.clear()
            self.last_target = target
        previous = hosts.previous_hosts(connected, target, known)
        self.retry = {path: until for path, until in self.retry.items() if path in previous}
        for path in previous:
            if time.monotonic() < self.retry.get(path, 0) or hosts.selected() != target:
                continue
            self.retry[path] = time.monotonic() + 5
            try:
                await asyncio.wait_for(call(bus, path, "org.bluez.Device1", "Disconnect"), 1.2)
            except (RuntimeError, asyncio.TimeoutError):
                print("Previous device disconnect pending.", flush=True)
        if previous:
            raise ValueError("Switching devices. Waiting for the previous connection to close.")
        reason = hosts.waiting_reason(target, paired, connected)
        if reason:
            raise ValueError(reason)


async def bluez_owner(bus):
    reply = await bus.call(Message(destination="org.freedesktop.DBus", path="/org/freedesktop/DBus",
        interface="org.freedesktop.DBus", member="GetNameOwner", signature="s", body=["org.bluez"]))
    if not reply or reply.message_type == MessageType.ERROR:
        raise RuntimeError("Bluetooth daemon unavailable")
    return reply.body[0]


async def maintain_advertising(bus, owner, ads):
    manager = "org.bluez.LEAdvertisingManager1"
    current = "off"
    while True:
        # BlueZ owns both the HID service and advertisements. A new daemon
        # needs full registration, even if the keyboard process is still up.
        if await bluez_owner(bus) != owner:
            raise RuntimeError("Bluetooth daemon changed. Re-registering keyboard.")
        props, = await call(bus, "/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")
        paired, connected = hosts.snapshot(props)
        adapter = props[HCI]
        pairing = adapter["org.bluez.Adapter1"]["Pairable"].value
        wanted = hosts.advertisement(pairing, paired, connected, hosts.selected())
        if current != "off":
            path, ad = ads[current]
            if ad.released or not adapter[manager]["ActiveInstances"].value or current != wanted:
                try:
                    await call(bus, HCI, manager, "UnregisterAdvertisement", "o", [path])
                except RuntimeError as exc:
                    if "DoesNotExist" not in str(exc):
                        raise
                current = "off"
                print("Advertisement off.")
        if wanted != current:
            path, ad = ads[wanted]
            ad.released = False
            await call(bus, HCI, manager, "RegisterAdvertisement", "oa{sv}", [path, {}])
            current = wanted
            print("Advertisement:", current)
        await asyncio.sleep(.5)


class KeyboardGate:
    """Serialize short probes without ever queuing two dictations."""
    def __init__(self):
        self.lock = asyncio.Lock()
        self.typing = False

    @asynccontextmanager
    async def enter(self, typing):
        if self.typing:
            raise ValueError("Keyboard is typing.")
        if typing:
            self.typing = True
        try:
            try:
                await asyncio.wait_for(self.lock.acquire(), timeout=.15)
            except asyncio.TimeoutError:
                raise ValueError("Switching devices. Try again when ready.")
            try:
                yield
            finally:
                self.lock.release()
        finally:
            if typing:
                self.typing = False


async def main():
    bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
    owner = await bluez_owner(bus)
    bus.export(SERVICE, HidService())

    def characteristic(name, short, flags, value, kind=None):
        path = SERVICE + "/" + name
        obj = Characteristic(short, flags, value)
        bus.export(path, obj)
        if kind:
            bus.export(path + "/reference", ReportReference(path, kind))
        return obj

    read = "read encrypt-read"
    write = "write-without-response encrypt-write"
    characteristic("info", "2a4a", read, bytes([0x11, 1, 0, 2]))
    characteristic("map", "2a4b", read, REPORT_MAP)
    characteristic("control", "2a4c", write, bytes(1))
    protocol = characteristic("mode", "2a4e", read+" "+write, bytes([1]))
    normal = characteristic("input", "2a4d", read+" notify", RELEASE, 1)
    characteristic("output", "2a4d", read+" write "+write, bytes(1), 2)
    boot = characteristic("boot", "2a22", read+" notify", RELEASE)
    characteristic("led", "2a32", read+" write "+write, bytes(1))
    ads = {"pair": (ADV, Advertising()), "reconnect": (ADV+"_quiet", ReconnectAdvertisement())}
    for path, ad in ads.values():
        bus.export(path, ad)
    await call(bus, HCI, "org.bluez.GattManager1", "RegisterApplication", "oa{sv}", [ROOT, {}])
    print("Keyboard registered.")
    destination = Destination()
    report_gap = float(os.getenv("TYPEWHISPERER_REPORT_MS", "8")) / 1000
    gate = KeyboardGate()
    guard = OutputGuard()

    async def client(reader, writer):
        try:
            line = await asyncio.wait_for(reader.readline(), 3)
            if not line.endswith(b"\n"):
                raise ValueError("Invalid request or busy keyboard.")
            target = hosts.selected()
            async with gate.enter(line != b"\n"):
                await destination.check(bus, target, line == b"\n")
                channel = normal if protocol.value == b"\x01" else boot
                if not channel.subscribed:
                    raise ValueError("Connected. Waiting for keyboard input to be enabled.")
                epoch = channel.epoch
                keys, receipt = guard.prepare(line[:-1], (target, channel.short, epoch))
                if not keys:  # Readiness probe, never emit a report.
                    writer.write(b"OK\n")
                    return
                guard.current = None
                try:
                    for key in keys:
                        await destination.check(bus, target, False)
                        if not channel.subscribed or channel.epoch != epoch or reader.at_eof():
                            raise ValueError("Typing stopped.")
                        channel.send(key)
                        await asyncio.sleep(report_gap)
                        channel.send(RELEASE)
                        await asyncio.sleep(report_gap)
                finally:
                    channel.send(RELEASE)
                guard.current = receipt
            writer.write(b"OK\n")
        except (OSError, RuntimeError, ValueError, asyncio.TimeoutError) as exc:
            writer.write((str(exc)+"\n").encode())
        finally:
            writer.close()

    os.umask(0o077)
    server = await asyncio.start_unix_server(client, path=SOCKET)
    async with server:
        await asyncio.gather(server.serve_forever(), maintain_advertising(bus, owner, ads))


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
