# PasteDB Nearby Transfer

> Send a PasteDB link to a nearby device without manually copying it, scanning a QR code, or using a messaging app.

PasteDB Nearby Transfer uses **WebSockets**, the browser's **Geolocation API**, and temporary receiver registration to discover nearby devices and deliver a paste URL.

- **Project:** https://pastedb.netlify.app/
- **Transfer page:** https://pastedb.netlify.app/transfer
- **GitHub:** https://github.com/sorathiya903/pastedb

---

## 1. The big picture

Nearby Transfer has two roles:

- **Receiver:** temporarily makes their device discoverable.
- **Sender:** searches for discoverable receivers and chooses one to receive the current paste URL.

The backend is the meeting point between them. It keeps track of active receiver connections, returns nearby devices to the sender, and forwards the selected URL.

```mermaid
flowchart LR
    R["📱 Receiver<br/>Transfer page"] -->|"register"| B["PasteDB Backend<br/>FastAPI + WebSockets"]
    S["💻 Sender<br/>Paste viewer"] -->|"find devices"| B
    S -->|"send receiver ID + URL"| B
    B -->|"incoming URL"| R
    R -->|"opens URL in browser"| P["PasteDB Paste Viewer"]

    style R fill:#DCFCE7,stroke:#16A34A,color:#14532D
    style S fill:#DBEAFE,stroke:#2563EB,color:#1E3A8A
    style B fill:#F1F5F9,stroke:#64748B,color:#0F172A
    style P fill:#EDE9FE,stroke:#7C3AED,color:#4C1D95
```

**Important:** The WebSocket transfers the paste URL, not the actual paste content. The receiver's browser loads the paste separately after opening that URL.

## 2. Receiver: becoming discoverable

The receiver opens the [PasteDB Transfer Page](https://pastedb.netlify.app/transfer) and deliberately activates discovery.

Activation methods:

- **Mobile:** hold three fingers on the screen for three seconds.
- **Mobile:** press and hold the **Be Discoverable** button for three seconds.
- **Desktop/Laptop:** press and hold the **Be Discoverable** button for three seconds.

After activation, the browser requests location permission. If permission is granted, the receiver sends latitude and longitude. If permission is denied or unavailable, the receiver can register without coordinates.

```mermaid
flowchart TD
    A["Open Transfer Page"] --> B["Activate discovery"]
    B --> C["Hold for 3 seconds"]
    C --> D{"Location available?"}
    D -->|"Yes"| E["Get latitude + longitude"]
    D -->|"No"| F["Use null coordinates"]
    E --> G["Connect to WebSocket"]
    F --> G
    G --> H["Send register message"]
    H --> I["Backend creates receiver ID"]
    I --> J["Receiver becomes discoverable"]

    style J fill:#DCFCE7,stroke:#16A34A,color:#14532D
```

The receiver connects to:

```text
/ws/nearby?role=receiver
```

It sends a registration message similar to:

```json
{
  "action": "register",
  "lat": 22.30,
  "lon": 73.18
}
```

The coordinates are illustrative.

The backend creates a UUID for the receiver and stores:

- Its WebSocket connection.
- The time it registered.
- Its latitude and longitude, if available.
- A basic device/browser label derived from the User-Agent header.

The backend responds with:

```json
{
  "type": "registered"
}
```

The frontend then shows that the device is discoverable and starts its ten-second countdown.

## 3. Sender: discovering nearby devices

The sender opens a paste in PasteDB and selects **Nearby Share**.

The sender's browser connects to:

```text
/ws/nearby
```

It requests the sender's location and sends a `find` message:

```json
{
  "action": "find",
  "lat": 22.30,
  "lon": 73.18
}
```

If location access is unavailable, the sender sends:

```json
{
  "action": "find",
  "lat": null,
  "lon": null
}
```

The sender repeats the discovery request approximately every two seconds while the Nearby Share modal is open. This refreshes the device list.

```mermaid
sequenceDiagram
    participant S as Sender browser
    participant B as PasteDB backend
    participant R as Registered receiver

    S->>B: Open WebSocket
    loop About every 2 seconds
        S->>B: find + sender coordinates
        B->>B: Check registered receivers
        B->>B: Calculate distances where possible
        B-->>S: devices list
        S->>S: Refresh device list
    end
```

The sender sends a `find` action; it does **not** register itself as a receiver in the supplied sender code.

## 4. How nearby discovery works

When the backend receives a `find` request, it checks the receivers currently stored in its in-memory registry.

- If both sender and receiver have coordinates, the backend calculates their approximate geographic distance.
- Receivers within **110 metres** are included.
- If either device has no coordinates, the receiver is included without a distance value.

PasteDB uses the **Haversine formula** to estimate the distance between two latitude/longitude points while accounting for the Earth's curvature. The calculation uses an Earth radius of approximately 6,371,000 metres.

```mermaid
flowchart TD
    A["Backend checks a registered receiver"] --> B{"Sender and receiver<br/>both have coordinates?"}
    B -->|"Yes"| C["Calculate distance<br/>using Haversine formula"]
    C --> D{"Distance ≤ 110 m?"}
    D -->|"Yes"| E["Include receiver<br/>with distance"]
    D -->|"No"| F["Do not include receiver"]
    B -->|"No"| G["Include receiver<br/>without distance"]

    style E fill:#DCFCE7,stroke:#16A34A,color:#14532D
    style G fill:#DBEAFE,stroke:#2563EB,color:#1E3A8A
    style F fill:#FEE2E2,stroke:#DC2626,color:#7F1D1D
```

The backend returns a response similar to:

```json
{
  "type": "devices",
  "devices": [
    {
      "id": "receiver-uuid",
      "name": "Chrome on Android",
      "distance": 42
    }
  ]
}
```

The distance is in metres. It is an approximate location-based estimate, not a guarantee that two devices are in the same room or physically reachable.

## 5. Sending the paste

When the sender chooses a device, the frontend sends the receiver's ID and the current page URL:

```json
{
  "action": "send",
  "receiver": "receiver-uuid",
  "url": "https://pastedb.netlify.app/p/example"
}
```

The backend looks up the selected receiver. If the receiver is still registered, it forwards the URL over that receiver's WebSocket:

```json
{
  "type": "incoming",
  "url": "https://pastedb.netlify.app/p/example"
}
```

The backend then closes the receiver's WebSocket, removes its registration, and responds to the sender:

```json
{
  "type": "sent"
}
```

```mermaid
sequenceDiagram
    participant S as Sender
    participant B as PasteDB backend
    participant R as Receiver

    S->>B: send(receiver ID, current URL)
    B->>B: Find receiver in registry
    B->>R: incoming(URL)
    B->>B: Close receiver socket + remove entry
    B-->>S: sent
    R->>R: Show loading screen
    R->>R: Navigate to received URL
    R->>P: Browser opens PasteDB paste
```

## 6. Receiving the paste

When the receiver gets the `incoming` message, its frontend:

1. Optionally vibrates if the device supports vibration.
2. Stores the received URL.
3. Displays a loading screen.
4. Waits briefly.
5. Navigates to the received URL.

The browser then loads the paste through PasteDB's normal paste-viewing page.

This is why Nearby Transfer does not need to send the paste's text or code through the WebSocket. It only needs to deliver the URL.

## 7. Temporary receiver registration and cleanup

The backend currently defines:

| Setting | Value | Meaning |
|---|---:|---|
| `MAX_RECEIVERS` | 5 | Maximum registered receivers in one backend process |
| `TIMEOUT` | 10 seconds | Receiver registration lifetime |
| Cleanup interval | 1 second | How often the cleanup task checks registrations |
| Discovery radius | 110 metres | Maximum distance when both devices have coordinates |
| Sender refresh | About 2 seconds | How often the sender repeats discovery |

A background cleanup task checks receiver registration timestamps. When a registration is older than the timeout, the backend closes its WebSocket and removes its entry.

```mermaid
flowchart LR
    A["Receiver registers"] --> B["Stored in backend registry"]
    B --> C["10-second window"]
    C --> D{"URL delivered<br/>before timeout?"}
    D -->|"Yes"| E["Close socket<br/>remove receiver"]
    D -->|"No"| F["Cleanup task expires it"]

    style E fill:#DCFCE7,stroke:#16A34A,color:#14532D
    style F fill:#FEF3C7,stroke:#D97706,color:#78350F
```

The frontend countdown is a visual indicator. The backend cleanup task independently enforces the registration timeout.

## 8. Device identification

The backend reads the WebSocket connection's User-Agent header and derives a basic browser/device label. Examples include:

- Chrome on Android
- Safari on iPhone
- Firefox on Desktop
- Edge on Desktop

This gives the sender a simple way to distinguish discovered devices without requiring users to set custom device names.

## 9. Privacy and security considerations

### Location

Browser geolocation is used to improve nearby discovery. The browser asks the user for permission. If location is unavailable, the supplied implementation can still discover receivers without calculating a distance.

Location-based discovery is approximate and depends on the accuracy of the browser-provided coordinates.

### E2EE URL fragments

**Important implementation detail:** The supplied sender code sends `location.href` to the backend. This includes the URL fragment (`#...`) when one exists.

PasteDB's guest E2EE flow can place a decryption key in the URL fragment. Therefore, if a guest E2EE URL is shared through this Nearby Transfer implementation, its fragment—and potentially its decryption key—is included in the WebSocket message sent to the backend.

Do not assume that the normal guest E2EE URL-fragment privacy property applies unchanged to this transfer path. A safer design should avoid sending the secret fragment through the backend and use a separately designed protected key handoff if guest E2EE transfers are supported.

### Public-paste validation

The Transfer Page describes receiving public pastes. However, the backend handler supplied for review forwards the provided URL without independently checking whether it points to a public paste.

Therefore, the public-only restriction is **not enforced by that backend handler itself**. Enforce this rule on the server before treating it as a security guarantee.

### Temporary registry

The receiver registry is a Python in-memory dictionary. It exists within the running backend process. If the application runs multiple workers or instances, each process can have a separate registry unless shared coordination is added.

## 10. Current implementation limitations

The implementation is lightweight, but the supplied code has some limitations worth keeping in mind:

- The five-receiver limit applies to one backend process, not necessarily the entire deployment.
- Location-based filtering depends on browser permission and location accuracy.
- Receivers without coordinates can be listed without a distance.
- The backend handler shown does not validate that a transferred URL is public.
- The sender sends the complete current URL, including any fragment.
- Receiver lifecycle and reconnect behavior should be tested carefully around timeout and successful delivery.
- The in-memory registry would need shared coordination for a multi-worker deployment.

## 11. Complete workflow

```mermaid
flowchart TD
    A["Receiver opens Transfer Page"] --> B["Activates discoverability"]
    B --> C["Registers with backend"]
    D["Sender opens a PasteDB paste"] --> E["Opens Nearby Share"]
    E --> F["Sends find request"]
    C --> G["Backend holds temporary receiver entry"]
    F --> H["Backend checks available receivers"]
    G --> H
    H --> I["Sender sees discovered devices"]
    I --> J["Sender selects a receiver"]
    J --> K["Backend forwards paste URL"]
    K --> L["Receiver browser opens URL"]
    L --> M["PasteDB loads the paste"]

    style M fill:#DCFCE7,stroke:#16A34A,color:#14532D
```

## Conclusion

PasteDB Nearby Transfer makes sharing a paste between devices more convenient by combining WebSockets, browser geolocation, and temporary device discovery.

Instead of copying a link, sending it through another application, or scanning a QR code, users can make one device discoverable, select it from another device, and open the paste directly.

**No QR code. No manual copy-paste. No messaging apps. Just nearby paste sharing.**

---

*This document describes the implementation details shared for review. Verify the deployed code before treating every behavior as a guarantee of the live application.*
