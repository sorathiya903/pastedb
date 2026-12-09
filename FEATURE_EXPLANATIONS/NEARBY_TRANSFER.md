# 📡 How PasteDB Nearby Transfer Works

PasteDB Nearby Transfer allows users to instantly send public paste links to other devices in close physical proximity without needing to copy URLs, scan QR codes, or type anything.

The transfer architecture combines real-time WebSockets, browser geolocation, and intentional touch/hold gestures to securely pair nearby devices for a brief discovery window.

---

## 📚 Table of Contents

- [Overview](#-overview)
- [1. Becoming Discoverable (Receiver)](#1-becoming-discoverable-receiver)
- [2. Finding Nearby Devices (Sender)](#2-finding-nearby-devices-sender)
- [3. Proximity & Device Identification](#3-proximity--device-identification)
- [4. Sending & Receiving the Paste](#4-sending--receiving-the-paste)
- [5. Session Lifecycle & Limits](#5-session-lifecycle--limits)
- [6. Privacy & Security Notes](#6-privacy--security-notes)

---

## 🌐 Overview

Nearby Transfer uses a real-time WebSocket relay (`/ws/nearby`) to match a **Sender** (viewing a paste) with an active **Receiver** (waiting on the `/transfer` page).

To prevent accidental or unwanted transfers, receivers must intentionally hold a gesture or button to become visible for **10 seconds**.

```mermaid
flowchart TD
    A["📱 Receiver opens /transfer"] --> B["✋ Holds 3 Fingers or Button (3s)"]
    B --> C["📡 Registers as Discoverable (10s window)"]
    C --> D["☁️ PasteDB WebSocket Server"]

    E["💻 Sender views Paste"] --> F["🔍 Opens Nearby Share Modal"]
    F --> D
    D --> G["📋 Lists Nearby Devices"]
    G --> H["👆 Sender Selects Device"]
    H --> D
    D --> I["🚀 Pushes URL to Receiver"]
    I --> J["📄 Receiver Auto-Opens Paste"]

    style C fill:#1e3a8a,stroke:#3b82f6,color:#fff
    style D fill:#312e81,stroke:#8b5cf6,color:#fff
    style J fill:#065f46,stroke:#10b981,color:#fff
```

<details>
<summary>💡 Why use WebSockets instead of Bluetooth or Wi-Fi Direct?</summary>

Standard web browsers have strict security restrictions around accessing hardware Bluetooth or local peer-to-peer Wi-Fi APIs across all platforms (especially iOS Safari).

Using WebSockets paired with geolocation and short-lived discovery windows provides an instant, cross-platform "AirDrop-like" experience directly in any mobile or desktop browser.

</details>

---

## 1. 📱 Becoming Discoverable (Receiver)

To receive a paste, a user navigates to the PasteDB `/transfer` page. Upon loading, the browser establishes a background WebSocket connection (`role=receiver`) and waits in standby.

### Receiver activation workflow

```mermaid
flowchart TD
    A["🌐 Open /transfer Page"] --> B["🔌 Connect to WebSocket (Standby)"]
    B --> C{"Input Method?"}

    C -->|Touchscreen| D["✋ Hold 3 Fingers on Screen"]
    C -->|Desktop / Mouse| E["🖱️ Press & Hold Discover Button"]

    D --> F["⏱️ 3-Second Hold Countdown"]
    E --> F

    F -->|Released Early| B
    F -->|Completed 3s| G["📍 Request GPS Coordinates"]
    G --> H["📡 Send 'register' Action to Server"]
    H --> I["🟢 Discoverable for 10 Seconds"]

    style B fill:#1e3a8a,stroke:#3b82f6,color:#fff
    style H fill:#312e81,stroke:#8b5cf6,color:#fff
    style I fill:#065f46,stroke:#10b981,color:#fff
```

### How intentional activation works

- **Touch Devices:** Touching and holding **3 fingers** anywhere on the screen triggers the 3-second countdown.
- **Desktop Devices:** Pressing and holding the **Become Discoverable** button triggers the same 3-second countdown.
- **Releasing Early:** If the user lifts their fingers or releases the button before 3 seconds, the registration is canceled.

<details>
<summary>🔍 Why require a 3-second hold?</summary>

Requiring a deliberate 3-second hold ensures that a device only broadcasts its availability when the user actively intends to receive a link, preventing background tabs from cluttering the nearby devices list.

</details>

---

## 2. 💻 Finding Nearby Devices (Sender)

When a user is viewing a paste and clicks the **Nearby Share** button, the modal opens and connects to the `/ws/nearby` WebSocket endpoint.

### Sender discovery workflow

```mermaid
flowchart TD
    A["👆 Click Nearby Share Button"] --> B["🪟 Open Nearby Modal"]
    B --> C["🔌 Connect to WebSocket"]
    C --> D["📍 Fetch Sender Coordinates"]
    D --> E["🔄 Send 'find' Action (Every 2s)"]
    E --> F["☁️ Server Filters Active Receivers"]
    F --> G{"Devices Found?"}

    G -->|No| H["📡 Show 'No devices found' Prompt"]
    G -->|Yes| I["📱 Render Device Cards + Distance"]

    H --> E
    I --> E

    style C fill:#1e3a8a,stroke:#3b82f6,color:#fff
    style F fill:#312e81,stroke:#8b5cf6,color:#fff
    style I fill:#065f46,stroke:#10b981,color:#fff
```

### Real-time polling

- Once connected, the sender automatically polls the server every **2 seconds** using the `find` action.
- As soon as a nearby receiver finishes their 3-second hold and registers, the next refresh cycle immediately displays their device card on the sender's screen.

---

## 3. 📍 Proximity & Device Identification

The PasteDB backend processes incoming registration and search requests to match devices safely and display human-readable names.

### Proximity matching logic

```mermaid
flowchart TD
    A["📥 Server Receives 'find' Request"] --> B{"Both Devices Shared GPS?"}

    B -->|Yes| C["📐 Calculate Haversine Distance"]
    C --> D{"Distance <= 110 meters?"}
    D -->|Yes| E["✅ Include Device + Exact Meters"]
    D -->|No| F["🚫 Exclude Device"]

    B -->|"No (Location Denied)"| G["⚠️ Fallback: Include Active Device"]
    G --> H["🏷️ Label: 'Distance unavailable'"]

    style C fill:#1e3a8a,stroke:#3b82f6,color:#fff
    style E fill:#065f46,stroke:#10b981,color:#fff
    style F fill:#7f1d1d,stroke:#ef4444,color:#fff
```

### How devices are named

When a receiver registers, the server inspects the browser's `User-Agent` header to generate a clean, recognizable label without exposing personal account details:

| Detected Platform | Detected Browser | Resulting Device Name |
|---|---|---|
| Android | Chrome | `Chrome on Android` |
| iPhone / iPad | Safari | `Safari on iPhone` / `Safari on iPad` |
| Desktop | Edge / Firefox | `Edge on Desktop` / `Firefox on Desktop` |

<details>
<summary>💡 What happens if a user denies location permissions?</summary>

If either the sender or receiver denies browser geolocation access, `lat` and `lon` are sent as `null`.

Instead of breaking the feature, PasteDB falls back to showing active receivers in the 10-second window with the label **"Distance unavailable"** so transfers still work seamlessly.

</details>

---

## 4. 🚀 Sending & Receiving the Paste

Once the sender sees the target device card in their modal, transferring the paste takes a single tap.

### Transfer execution workflow

```mermaid
flowchart TD
    A["👆 Sender Taps Device Card"] --> B["⏳ Show Loading Spinner on Card"]
    B --> C["📤 Send 'send' Action + Receiver ID + URL"]
    C --> D["☁️ PasteDB Server"]

    D --> E["📨 Push 'incoming' + URL to Receiver"]
    D --> F["🧹 Remove Receiver from Active Pool"]
    D --> G["✅ Send 'sent' Confirmation to Sender"]

    E --> H["📳 Vibrate Device & Show Loading Screen"]
    H --> I["🔗 Redirect Receiver to Paste URL (2.8s)"]
    G --> J["🎉 Show 'Transfer Complete' & Close Modal"]

    style D fill:#312e81,stroke:#8b5cf6,color:#fff
    style I fill:#065f46,stroke:#10b981,color:#fff
    style J fill:#065f46,stroke:#10b981,color:#fff
```

### Step-by-step handoff

1. **Sender Action:** Tapping a device card sends the receiver's unique session `id` and the current `location.href` to the server.
2. **Server Relay:** The server looks up the receiver's active WebSocket, pushes the `incoming` payload containing the URL, and immediately closes and removes the receiver from the active pool.
3. **Receiver Redirect:** The receiver's phone triggers a short haptic vibration (`[200, 100, 200]`), displays the full-screen PasteDB loading animation, and redirects to the paste URL after **2.8 seconds**.
4. **Sender Confirmation:** The sender sees **"Transfer Complete"** and the modal automatically closes after **1.5 seconds**.

---

## 5. ⏱️ Session Lifecycle & Limits

To keep the discovery pool fast, clean, and spam-free, the backend runs a background cleanup task every second.

| Parameter | Value | Purpose |
|---|---|---|
| **Hold Duration** | `3 seconds` | Prevents accidental discovery activation |
| **Discovery Window** | `10 seconds` | Automatically expires visibility if no paste is received |
| **Max Proximity Radius** | `110 meters` | Filters out distant devices when GPS is enabled |
| **Sender Poll Interval** | `2 seconds` | Keeps the nearby device list updated in real time |
| **Max Concurrent Receivers** | `5 devices` | Protects the active discovery pool from flooding |

```mermaid
flowchart TD
    A["🟢 Receiver Registered"] --> B["⏱️ Background Cleaner Checks Every 1s"]
    B --> C{"Event Triggered?"}

    C -->|Paste Received| D["🔒 Close Socket & Remove Immediately"]
    C -->|10 Seconds Elapsed| E["⌛ Timeout Reached: Close & Remove"]
    C -->|Tab Closed / Disconnected| F["🔌 Cleanup on Disconnect"]

    style A fill:#1e3a8a,stroke:#3b82f6,color:#fff
    style D fill:#065f46,stroke:#10b981,color:#fff
    style E fill:#312e81,stroke:#8b5cf6,color:#fff
```

<details>
<summary>⚠️ What happens if 5 receivers are already active?</summary>

The server enforces a cap of `MAX_RECEIVERS = 5` simultaneous discoverable devices. If a 6th user attempts to register while all 5 slots are active, the server returns a `full` status message, prompting the user to try again in a few seconds once a 10-second window expires.

</details>

---

## 6. 🛡️ Privacy & Security Notes

- 🌐 **Public Pastes Only:** Nearby Transfer is designed for sharing public paste links quickly across nearby devices.
- 📍 **Ephemeral Coordinates:** GPS coordinates are held strictly in server memory (`receivers` dictionary) for distance calculation and are wiped as soon as the 10-second window ends or the transfer completes.
- 🕵️ **Anonymous Device Labels:** Other users only see your browser and OS type (e.g., *Chrome on Android*), never your IP address, username, or email.
- 🔒 **One-Time Discovery Window:** Once a receiver accepts a paste, their session is immediately closed and removed so no one else can send unsolicited links afterward.

---

## 📡 Summary

PasteDB Nearby Transfer bridges the gap between devices sitting in the same room.

By pairing intentional 3-second hold gestures with a 10-second WebSocket discovery window and proximity filtering, users can beam links from one screen to another in seconds.

**Hold to appear. Tap to send. Open instantly.**

---

<div align="center">

### 📡 Ready to try it?

[Open Nearby Transfer Page](https://pastedb.netlify.app/transfer)
<br> Or <br>
[Share this paste](https://pastedb.netlify.app/paste/guide?ripple=true)
<br>
[← Back to PasteDB](../README.md)

</div>
