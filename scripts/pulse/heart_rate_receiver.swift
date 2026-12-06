// Live heart rate from any device that broadcasts the standard Bluetooth Heart Rate service (0x180D):
// WHOOP with Heart Rate Broadcast on, Polar and Garmin chest straps, many watches in "broadcast heart rate" mode.
// Each Heart Rate Measurement notification (0x2A37) is stored as it arrives in a local SQLite file, table `pulse`,
// which the dashboard reads. Nothing is estimated: a notification that reports no skin contact is skipped.
//
// Usage: mealth-pulse /path/to/pulse.sqlite3 [name-filter]
//        mealth-pulse --selftest
// Built into a small background app by install_pulse_receiver.sh; launchd keeps it running.
import CoreBluetooth
import Foundation
import SQLite3

let heartRateService = CBUUID(string: "180D")
let heartRateMeasurement = CBUUID(string: "2A37")

func log(_ text: String) {
    FileHandle.standardError.write(("[\(ISO8601DateFormatter().string(from: Date()))] " + text + "\n").data(using: .utf8)!)
}

/// Heart Rate Measurement per the Bluetooth GATT spec: a flags byte, then UInt8 or UInt16 beats per minute.
/// Flags bit 0: value is UInt16; bit 2: contact sensing supported; bit 1: contact detected.
/// Returns nil when the sensor says there is no skin contact or the value is implausible.
func beatsPerMinute(_ data: Data) -> Int? {
    let bytes = [UInt8](data)
    guard let flags = bytes.first else { return nil }
    if flags & 0b110 == 0b100 { return nil }
    let value: Int
    if flags & 1 == 1 {
        guard bytes.count >= 3 else { return nil }
        value = Int(bytes[1]) | Int(bytes[2]) << 8
    } else {
        guard bytes.count >= 2 else { return nil }
        value = Int(bytes[1])
    }
    return (20...250).contains(value) ? value : nil
}

func selftest() -> Int32 {
    let cases: [([UInt8], Int?)] = [
        ([0x00, 72], 72),               // UInt8 value, contact sensing not supported
        ([0x06, 64], 64),               // contact supported and detected
        ([0x04, 64], nil),              // contact supported, not detected
        ([0x01, 0x2C, 0x01], nil),      // UInt16 300 bpm is implausible
        ([0x01, 0x5A, 0x00], 90),       // UInt16 90
        ([0x10, 61, 0x00, 0x04], 61),   // RR intervals present after the value
        ([0x01, 0x5A], nil),            // truncated UInt16
        ([], nil),
    ]
    var failed = 0
    for (bytes, expected) in cases where beatsPerMinute(Data(bytes)) != expected {
        failed += 1
        log("selftest failed for \(bytes)")
    }
    print(failed == 0 ? "selftest ok (\(cases.count) cases)" : "selftest failed: \(failed)")
    return failed == 0 ? 0 : 1
}

final class PulseStore {
    private var db: OpaquePointer?
    private var insert: OpaquePointer?
    private let day: DateFormatter = {
        let format = DateFormatter()
        format.locale = Locale(identifier: "en_US_POSIX")
        format.timeZone = TimeZone.current
        format.dateFormat = "yyyy-MM-dd"
        return format
    }()

    init(path: String) {
        guard sqlite3_open(path, &db) == SQLITE_OK else { fatalError("Cannot open the pulse store") }
        sqlite3_busy_timeout(db, 3000)
        sqlite3_exec(db, "CREATE TABLE IF NOT EXISTS pulse (session TEXT, stamp INTEGER, day TEXT, bpm INTEGER,"
            + " PRIMARY KEY (session, stamp)); CREATE INDEX IF NOT EXISTS pulse_timestamp ON pulse(stamp);", nil, nil, nil)
        guard sqlite3_prepare_v2(db, "INSERT OR IGNORE INTO pulse VALUES (?, ?, ?, ?)", -1, &insert, nil) == SQLITE_OK
        else { fatalError("Cannot prepare the pulse store") }
        chmod(path, 0o600)
    }

    func save(device: String, bpm: Int, at moment: Date) {
        let transient = unsafeBitCast(-1, to: sqlite3_destructor_type.self)
        sqlite3_reset(insert)
        sqlite3_bind_text(insert, 1, device, -1, transient)
        sqlite3_bind_int64(insert, 2, Int64((moment.timeIntervalSince1970 * 1000).rounded()))
        sqlite3_bind_text(insert, 3, day.string(from: moment), -1, transient)
        sqlite3_bind_int64(insert, 4, Int64(bpm))
        if sqlite3_step(insert) != SQLITE_DONE { log("Could not store a pulse sample") }
    }
}

final class Receiver: NSObject, CBCentralManagerDelegate, CBPeripheralDelegate {
    private var central: CBCentralManager!
    private var sensor: CBPeripheral?
    private let store: PulseStore
    private let filter: String?
    private var received = 0
    private var attempt = 0
    // Failed tries in a row. Out of range a sensor may still advertise but drop every link, so wait longer
    // between tries (5 s doubling up to a minute) and log only the first few and then every twentieth.
    private var failures = 0
    private var quiet: Bool { failures >= 3 && failures % 20 != 0 }

    init(store: PulseStore, filter: String?) {
        self.store = store
        self.filter = filter?.uppercased()
        super.init()
        central = CBCentralManager(delegate: self, queue: nil)
    }

    private func wanted(_ name: String?) -> Bool {
        guard let filter = filter, !filter.isEmpty else { return true }
        return name?.uppercased().contains(filter) == true
    }

    private func look() {
        guard central.state == .poweredOn, sensor == nil else { return }
        if let known = central.retrieveConnectedPeripherals(withServices: [heartRateService]).first(where: { wanted($0.name) }) {
            attach(known)
            return
        }
        if !central.isScanning {
            if !quiet { log("Looking for a heart rate broadcast" + (filter.map { " from \($0)" } ?? "")) }
            central.scanForPeripherals(withServices: [heartRateService], options: nil)
        }
    }

    private func attach(_ peripheral: CBPeripheral, signal: NSNumber? = nil) {
        central.stopScan()
        sensor = peripheral
        peripheral.delegate = self
        if !quiet {
            log("Connecting to \(peripheral.name ?? "sensor")" + (signal.map { ", signal \($0) dBm" } ?? "")
                + (failures > 0 ? ", try \(failures + 1)" : ""))
        }
        central.connect(peripheral, options: nil)
        attempt += 1
        let mine = attempt
        DispatchQueue.main.asyncAfter(deadline: .now() + 20) {
            guard mine == self.attempt, peripheral.state != .connected else { return }
            if !self.quiet { log("No answer from the sensor, looking again") }
            self.central.cancelPeripheralConnection(peripheral)
            self.failures += 1
            self.retry()
        }
    }

    private func retry() {
        attempt += 1
        sensor = nil
        let delay = failures == 0 ? 5.0 : min(5 * pow(2, Double(failures - 1)), 60)
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) { self.look() }
    }

    func centralManagerDidUpdateState(_ central: CBCentralManager) {
        switch central.state {
        case .poweredOn: look()
        case .unauthorized: log("Bluetooth access is not allowed for MEALTH Pulse in System Settings → Privacy & Security → Bluetooth")
        case .poweredOff: log("Bluetooth is off")
        default: log("Bluetooth state \(central.state.rawValue)")
        }
    }

    func centralManager(_ central: CBCentralManager, didDiscover peripheral: CBPeripheral,
                        advertisementData: [String: Any], rssi RSSI: NSNumber) {
        let name = peripheral.name ?? advertisementData[CBAdvertisementDataLocalNameKey] as? String
        if wanted(name) { attach(peripheral, signal: RSSI) }
    }

    func centralManager(_ central: CBCentralManager, didConnect peripheral: CBPeripheral) {
        if !quiet { log("Connected") }
        peripheral.discoverServices([heartRateService])
    }

    func centralManager(_ central: CBCentralManager, didFailToConnect peripheral: CBPeripheral, error: Error?) {
        if !quiet { log("Connection failed: \(error?.localizedDescription ?? "unknown")") }
        failures += 1
        retry()
    }

    func centralManager(_ central: CBCentralManager, didDisconnectPeripheral peripheral: CBPeripheral, error: Error?) {
        if received > 0 || !quiet {
            log("Sensor disconnected after \(received) samples: \(error?.localizedDescription ?? "no reason given")")
        }
        if received == 0 { failures += 1 }
        received = 0
        retry()
    }

    func peripheral(_ peripheral: CBPeripheral, didDiscoverServices error: Error?) {
        for service in peripheral.services ?? [] where service.uuid == heartRateService {
            peripheral.discoverCharacteristics([heartRateMeasurement], for: service)
        }
    }

    func peripheral(_ peripheral: CBPeripheral, didDiscoverCharacteristicsFor service: CBService, error: Error?) {
        for characteristic in service.characteristics ?? [] where characteristic.uuid == heartRateMeasurement {
            peripheral.setNotifyValue(true, for: characteristic)
        }
    }

    func peripheral(_ peripheral: CBPeripheral, didUpdateValueFor characteristic: CBCharacteristic, error: Error?) {
        guard error == nil, let data = characteristic.value, let bpm = beatsPerMinute(data) else { return }
        store.save(device: peripheral.name ?? "Heart rate sensor", bpm: bpm, at: Date())
        received += 1
        if received == 1 {
            log("Receiving heart rate" + (failures > 0 ? " after \(failures) failed tries" : ""))
            failures = 0
        }
    }
}

let arguments = CommandLine.arguments
if arguments.count == 2 && arguments[1] == "--selftest" {
    exit(selftest())
}
guard arguments.count == 2 || arguments.count == 3 else {
    log("Usage: mealth-pulse /path/to/pulse.sqlite3 [name-filter] | --selftest")
    exit(2)
}
let receiver = Receiver(store: PulseStore(path: arguments[1]), filter: arguments.count == 3 ? arguments[2] : nil)
RunLoop.main.run()
