# Phoenix Proximity iOS App Setup

This directory contains the source code for the custom iOS application designed to interface with the Project Phoenix Proximity Nodes.

## Files
- `BluetoothManager.swift`: CoreBluetooth logic for discovery, connection, and data decoding.
- `ContentView.swift`: SwiftUI dashboard with real-time visualization and phase controls.
- `PhoenixProximityApp.swift`: Main entry point for the iOS application.

## Setup Instructions (on your Mac)

1.  **Open Xcode**: Create a new iOS App project (SwiftUI).
2.  **Name the Project**: Use "Phoenix Proximity".
3.  **Add Files**: Copy the three `.swift` files from this directory into your Xcode project.
4.  **Configure Permissions**:
    - Open `Info.plist` (or the project "Info" tab).
    - Add the **"Privacy - Bluetooth Always Usage Description"** key.
    - Set its value to something like: "This app uses Bluetooth to connect to Proximity sensors."
5.  **Build and Run**: Connect your iPhone and run the app.

## Core Features
- **Auto-Scan**: Automatically finds peripherals named `ProxBench003-*`.
- **Live Feed**: Displays distance in large, black-and-white typography.
- **Alerts**: Visual red/green indicators for proximity detection.
- **Phase Control**: Segmented control for labeling data (Baseline vs. Approach).
