import Foundation
import CoreBluetooth
import Combine

/**
 BluetoothManager handles the low-level CoreBluetooth lifecycle.
 Optimized for Project Phoenix ProxBench003 nodes.
 */
class BluetoothManager: NSObject, ObservableObject, CBCentralManagerDelegate, CBPeripheralDelegate {
    @Published var isBluetoothPoweredOn = false
    @Published var discoveredPeripherals: [CBPeripheral] = []
    @Published var connectedPeripheral: CBPeripheral?
    @Published var distanceMM: Int32?
    @Published var connectionStatus: String = "Disconnected"
    @Published var rssi: Int = 0

    private var centralManager: CBCentralManager!
    
    // Project Phoenix UUIDs
    private let serviceUUID = CBUUID(string: "7b86e0b5-c1e4-4f60-9c2b-3a1d7e5f0001")
    private let characteristicUUID = CBUUID(string: "7b86e0b5-c1e4-4f60-9c2b-3a1d7e5f0002")
    private let deviceNamePrefix = "ProxBench003-"

    override init() {
        super.init()
        centralManager = CBCentralManager(delegate: self, queue: nil)
    }

    func startScanning() {
        guard centralManager.state == .poweredOn else { return }
        connectionStatus = "Scanning..."
        centralManager.scanForPeripherals(withServices: [serviceUUID], options: nil)
    }

    func connect(to peripheral: CBPeripheral) {
        centralManager.stopScan()
        connectedPeripheral = peripheral
        connectedPeripheral?.delegate = self
        centralManager.connect(peripheral, options: nil)
        connectionStatus = "Connecting..."
    }

    func disconnect() {
        if let peripheral = connectedPeripheral {
            centralManager.cancelPeripheralConnection(peripheral)
        }
    }

    // MARK: - CBCentralManagerDelegate

    func centralManagerDidUpdateState(_ central: CBCentralManager) {
        isBluetoothPoweredOn = (central.state == .poweredOn)
        if isBluetoothPoweredOn {
            startScanning()
        }
    }

    func centralManager(_ central: CBCentralManager, didDiscover peripheral: CBPeripheral, advertisementData: [String : Any], rssi RSSI: NSNumber) {
        let name = advertisementData[CBAdvertisementDataLocalNameKey] as? String ?? peripheral.name ?? "Unknown"
        if name.hasPrefix(deviceNamePrefix) {
            if !discoveredPeripherals.contains(peripheral) {
                discoveredPeripherals.append(peripheral)
                print("Found Phoenix Node: \(name)")
            }
        }
    }

    func centralManager(_ central: CBCentralManager, didConnect peripheral: CBPeripheral) {
        connectionStatus = "Connected"
        peripheral.discoverServices([serviceUUID])
    }

    func centralManager(_ central: CBCentralManager, didFailToConnect peripheral: CBPeripheral, error: Error?) {
        connectionStatus = "Failed: \(error?.localizedDescription ?? "Unknown")"
    }

    func centralManager(_ central: CBCentralManager, didDisconnectPeripheral peripheral: CBPeripheral, error: Error?) {
        connectionStatus = "Disconnected"
        connectedPeripheral = nil
        distanceMM = nil
        startScanning()
    }

    // MARK: - CBPeripheralDelegate

    func peripheral(_ peripheral: CBPeripheral, didDiscoverServices error: Error?) {
        guard let services = peripheral.services else { return }
        for service in services {
            if service.uuid == serviceUUID {
                peripheral.discoverCharacteristics([characteristicUUID], for: service)
            }
        }
    }

    func peripheral(_ peripheral: CBPeripheral, didDiscoverCharacteristicsFor service: CBService, error: Error?) {
        guard let characteristics = service.characteristics else { return }
        for characteristic in characteristics {
            if characteristic.uuid == characteristicUUID {
                // Subscribe to notifications
                peripheral.setNotifyValue(true, for: characteristic)
                // Also do an initial read
                peripheral.readValue(for: characteristic)
                print("Found Distance Characteristic")
            }
        }
    }

    func peripheral(_ peripheral: CBPeripheral, didUpdateValueFor characteristic: CBCharacteristic, error: Error?) {
        guard characteristic.uuid == characteristicUUID, let data = characteristic.value else { return }
        
        // Decode little-endian int32
        if data.count >= 4 {
            let value = data.withUnsafeBytes { $0.load(as: Int32.self) }
            DispatchQueue.main.async {
                self.distanceMM = value >= 0 ? value : nil
            }
        }
    }
    
    func peripheral(_ peripheral: CBPeripheral, didReadRSSI RSSI: NSNumber, error: Error?) {
        DispatchQueue.main.async {
            self.rssi = RSSI.intValue
        }
    }
}
