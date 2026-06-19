import SwiftUI

struct ProximityDashboardView: View {
    @StateObject private var btManager = BluetoothManager()
    @State private var threshold: Double = 200
    @State private var selectedPhase: String = "baseline_far"
    
    let phases = ["baseline_far", "close_approach", "return_far"]

    var body: some View {
        VStack(spacing: 20) {
            // Header
            Text("Phoenix Proximity")
                .font(.largeTitle)
                .fontWeight(.bold)
            
            // Connection Status
            HStack {
                Circle()
                    .fill(btManager.connectedPeripheral != nil ? Color.green : Color.red)
                    .frame(width: 10, height: 10)
                Text(btManager.connectionStatus)
                    .font(.subheadline)
            }
            
            Spacer()
            
            // Big Distance Display
            VStack {
                if let dist = btManager.distanceMM {
                    Text("\(dist)")
                        .font(.system(size: 100, weight: .black, design: .monospaced))
                    Text("mm")
                        .font(.title2)
                        .foregroundColor(.secondary)
                } else {
                    Text("---")
                        .font(.system(size: 100, weight: .black, design: .monospaced))
                        .foregroundColor(.secondary)
                }
            }
            
            // Detection Alert
            ZStack {
                RoundedRectangle(cornerRadius: 15)
                    .fill(isDetected ? Color.red.opacity(0.8) : Color.gray.opacity(0.2))
                    .frame(height: 60)
                
                Text(isDetected ? ">>> DETECTED <<<" : "Searching...")
                    .font(.headline)
                    .foregroundColor(isDetected ? .white : .primary)
            }
            .padding(.horizontal)
            
            Spacer()
            
            // Phase Controls
            VStack(alignment: .leading) {
                Text("Capture Phase")
                    .font(.caption)
                    .foregroundColor(.secondary)
                
                Picker("Phase", selection: $selectedPhase) {
                    ForEach(phases, id: \.self) { phase in
                        Text(phase.replacingOccurrences(of: "_", with: " ").capitalized)
                    }
                }
                .pickerStyle(SegmentedPickerStyle())
            }
            .padding()
            
            // Threshold Slider
            VStack(alignment: .leading) {
                HStack {
                    Text("Threshold")
                    Spacer()
                    Text("\(Int(threshold)) mm")
                }
                .font(.caption)
                .foregroundColor(.secondary)
                
                Slider(value: $threshold, in: 50...1000, step: 10)
            }
            .padding()
            
            // Devices List (if not connected)
            if btManager.connectedPeripheral == nil {
                List(btManager.discoveredPeripherals, id: \.identifier) { device in
                    Button(action: {
                        btManager.connect(to: device)
                    }) {
                        HStack {
                            Text(device.name ?? "Unknown Node")
                            Spacer()
                            Image(systemName: "chevron.right")
                        }
                    }
                }
                .frame(height: 150)
            } else {
                Button("Disconnect") {
                    btManager.disconnect()
                }
                .foregroundColor(.red)
                .padding(.bottom)
            }
        }
    }
    
    private var isDetected: Bool {
        guard let dist = btManager.distanceMM else { return false }
        return Double(dist) <= threshold
    }
}

struct ContentView_Previews: PreviewProvider {
    static var previews: some View {
        ProximityDashboardView()
    }
}
