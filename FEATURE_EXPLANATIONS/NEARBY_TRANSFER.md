# PasteDB Nearby Transfer — Architecture & Workflow

> A visual explanation of how PasteDB discovers a temporarily available receiver and sends a paste URL through a persistent WebSocket connection.

- **PasteDB:** https://pastedb.netlify.app/
- **Transfer page:** https://pastedb.netlify.app/transfer
- **GitHub:** https://github.com/sorathiya903/pastedb

---

## 1. The correct architecture

Nearby Transfer uses a **persistent WebSocket connection** between each browser and the FastAPI backend.

The receiver opens a WebSocket and registers itself when the user activates discovery. The sender opens its own WebSocket and sends `find` messages through that connection. The backend replies with the current list of eligible receivers.

The sender repeats the `find` message approximately every two seconds **over the same open WebSocket**. This is not repeated HTTP polling and it is not a new WebSocket connection every two seconds.

```mermaid
flowchart TD
    A["Receiver opens /transfer page"] --> B["Receiver creates WebSocket connection"]
    B --> C["Receiver socket stays open"]
    C --> D["User holds activation gesture for 3 seconds"]
    D --> E["Browser obtains location, if allowed"]
    E --> F["Receiver sends register message"]
    F --> G["Backend stores receiver connection and details"]

    H["Sender opens a paste"] --> I["Sender clicks Nearby Share"]
    I --> J["Sender creates WebSocket connection"]
    J --> K["Sender socket stays open"]
    K --> L["Sender sends find message"]
    L --> M["Backend checks registered receivers"]
    M --> N["Backend sends devices response"]
    N --> O["Sender updates device list"]
    O --> P["Sender sends another find message after about 2 seconds"]
    P --> L

    O --> Q["Sender selects a receiver"]
    Q --> R["Sender sends send message over same socket"]
    R --> S["Backend forwards incoming URL to receiver socket"]
    S --> T["Receiver browser opens the URL"]

    style G fill:#DCFCE7,stroke:#16A34A,color:#14532D
    style T fill:#DCFCE7,stroke:#16A34A,color:#14532D
```

**Key idea:** WebSocket provides the live communication channel. The `find` action is a message sent through that channel to request an updated device list.

## 2. Receiver lifecycle

The receiver page connects to the backend as soon as the page loads:

```text
WS_URL + "/ws/nearby?role=receiver"
```

The `role=receiver` query parameter is present in the frontend URL. In the backend code shown here, however, the query parameter is not read or used. The receiver becomes discoverable because it sends an action named `register`.

The receiver's WebSocket remains open while it waits for the user to activate discovery.

```mermaid
flowchart TD
    A["Open PasteDB Transfer page"] --> B["connect() creates WebSocket"]
    B --> C["Backend accepts connection"]
    C --> D["Socket is connected but not discoverable"]
    D --> E["User performs activation gesture"]
    E --> F["Hold for 3 seconds"]
    F --> G["registerReceiver() runs"]
    G --> H["Browser requests geolocation"]
    H --> I{"Location permission granted?"}
    I -->|"Yes"| J["Send register with latitude and longitude"]
    I -->|"No / unavailable"| K["Send register with null coordinates"]
    J --> L["Backend creates receiver UUID"]
    K --> L
    L --> M["Backend stores this WebSocket in receivers"]
    M --> N["Backend replies registered"]
    N --> O["Frontend shows Discoverable + 10-second timer"]

    style D fill:#DBEAFE,stroke:#2563EB,color:#1E3A8A
    style O fill:#DCFCE7,stroke:#16A34A,color:#14532D
```

The registration message has this shape when location is available:

```json
{
  "action": "register",
  "lat": 22.30,
  "lon": 73.18
}
```

If location is unavailable, the frontend sends:

```json
{
  "action": "register",
  "lat": null,
  "lon": null
}
```

The coordinates above are examples, not fixed values.

When the backend receives `register`, it:

1. Checks whether the receiver registry has reached `MAX_RECEIVERS`.
2. Creates a UUID for the receiver.
3. Stores the WebSocket, registration timestamp, coordinates, and detected device label.
4. Replies with `{"type":"registered"}`.

The receiver frontend then hides the activation button and displays the ten-second discoverability countdown.

## 3. Sender lifecycle: one WebSocket, repeated messages

When the user clicks **Nearby Share**, the sender:

1. Opens the Nearby Share modal.
2. Creates one WebSocket connection to `/ws/nearby`.
3. Waits for that socket to open.
4. Sends a `find` message.
5. Repeats the `find` message approximately every two seconds using the same socket.

The supplied sender code assigns `nearbySocket.onopen` twice. The second assignment replaces the first one. The effective handler is the second one: it defines `search()`, calls it immediately, and starts the two-second interval.

```mermaid
flowchart TD
    A["User clicks Nearby Share"] --> B["Create WebSocket: /ws/nearby"]
    B --> C["WebSocket opens"]
    C --> D["Define search()"]
    D --> E["Call search() immediately"]
    E --> F["Request current browser location"]
    F --> G["Send find message through existing socket"]
    G --> H["Backend replies with devices"]
    H --> I["Frontend renders or updates device cards"]
    I --> J["Wait about 2 seconds"]
    J --> K["Call search() again"]
    K --> F

    I --> L["User selects a device"]
    L --> M["Send action: send through the same socket"]
    M --> N["Wait for sent response"]

    style C fill:#DBEAFE,stroke:#2563EB,color:#1E3A8A
    style M fill:#DCFCE7,stroke:#16A34A,color:#14532D
```

Each `search()` call invokes `navigator.geolocation.getCurrentPosition()`. If location retrieval succeeds, it sends the current latitude and longitude. If it fails, it sends null coordinates.

Example discovery message:

```json
{
  "action": "find",
  "lat": 22.30,
  "lon": 73.18
}
```

Without location:

```json
{
  "action": "find",
  "lat": null,
  "lon": null
}
```

The sender does **not** register itself as a receiver in the supplied code. It only sends `find` and, after the user selects a device, `send`.

When the sender socket closes, the frontend clears the repeating interval.

## 4. How the backend finds receivers

The backend stores registered receivers in this in-memory dictionary:

```python
receivers = {}
```

A receiver entry contains:

| Stored value | Why it is stored |
|---|---|
| `ws` | The receiver's live WebSocket, used to deliver the incoming URL |
| `joined` | Registration time, used by timeout cleanup |
| `lat` and `lon` | Coordinates used for proximity filtering |
| `device` | Human-readable browser/device label |
| Dictionary key | UUID assigned to that receiver |

When the backend receives a `find` message, it loops through the current entries in `receivers`.

```mermaid
flowchart TD
    A["Backend receives find message"] --> B["Read sender latitude and longitude"]
    B --> C["Loop through registered receivers"]
    C --> D{"Sender has coordinates AND receiver has coordinates?"}
    D -->|"Yes"| E["Calculate geographic distance"]
    E --> F{"Distance is 110 metres or less?"}
    F -->|"Yes"| G["Add receiver with ID, name and distance"]
    F -->|"No"| H["Skip this receiver"]
    D -->|"No"| I["Add receiver with ID and name; distance omitted"]
    G --> J["Continue checking remaining receivers"]
    H --> J
    I --> J
    J --> K["Send devices response to sender"]

    style G fill:#DCFCE7,stroke:#16A34A,color:#14532D
    style I fill:#DBEAFE,stroke:#2563EB,color:#1E3A8A
    style H fill:#FEE2E2,stroke:#DC2626,color:#7F1D1D
```

### Distance calculation

The backend uses the Haversine formula to estimate the distance between two geographic coordinates. It uses an Earth radius of `6,371,000` metres.

If both devices have coordinates, only receivers at a calculated distance of **110 metres or less** are returned.

If either the sender or receiver has no coordinates, the backend includes that receiver without a distance value. In that case, the 110-metre filter cannot be applied.

The backend's response can look like this:

```json
{
  "type": "devices",
  "devices": [
    {
      "id": "receiver-uuid",
      "name": "Chrome on Android",
      "distance": 42
    },
    {
      "id": "another-receiver-uuid",
      "name": "Safari on iPhone"
    }
  ]
}
```

The second device has no `distance` field because a distance could not be calculated in that case.

## 5. What happens when the sender selects a device?

The sender's device card has a click handler. When clicked, the frontend sends a `send` message through the **same sender WebSocket connection** used for discovery.

The message contains:

- `action: "send"`
- The selected receiver's UUID.
- `location.href`, which is the current page URL.

```mermaid
flowchart TD
    A["Sender clicks a device card"] --> B["Show Sending paste status"]
    B --> C["Send action: send"]
    C --> D["Include receiver UUID"]
    D --> E["Include current location.href"]
    E --> F["Backend checks receiver registry"]
    F --> G{"Receiver UUID exists?"}
    G -->|"Yes"| H["Get receiver WebSocket"]
    H --> I["Send incoming message with URL"]
    I --> J["Close receiver WebSocket"]
    J --> K["Remove receiver from dictionary"]
    K --> L["Reply sent to sender"]
    G -->|"No"| M["No successful delivery response in supplied handler"]

    style L fill:#DCFCE7,stroke:#16A34A,color:#14532D
    style M fill:#FEE2E2,stroke:#DC2626,color:#7F1D1D
```

The forwarded message looks like:

```json
{
  "type": "incoming",
  "url": "https://pastedb.netlify.app/p/example"
}
```

The backend then sends this response to the sender:

```json
{
  "type": "sent"
}
```

**Implementation detail:** In the supplied backend, the `sent` response means the backend completed the send operation to the receiver's WebSocket. It is not a separate confirmation that the receiver finished loading the paste.

## 6. Receiver opens the paste

When the receiver gets a message with `type: "incoming"`, its frontend:

1. Optionally triggers device vibration.
2. Saves the received URL in the `url` variable.
3. Displays the full-screen receiving/loading screen.
4. Updates the status to indicate that the paste is opening.
5. Waits 2.8 seconds.
6. Navigates to the received URL using `location.href`.

```mermaid
flowchart TD
    A["Receiver WebSocket gets incoming message"] --> B["Read data.url"]
    B --> C["Optionally vibrate device"]
    C --> D["Show Receiving your paste screen"]
    D --> E["Wait 2.8 seconds"]
    E --> F["Set location.href to received URL"]
    F --> G["Browser navigates to PasteDB"]
    G --> H["Paste viewer loads the paste"]

    style H fill:#DCFCE7,stroke:#16A34A,color:#14532D
```

The actual paste content is loaded by the receiver's browser after navigation. The Nearby Transfer WebSocket carries the URL, not the paste body.

## 7. Receiver timeout and cleanup

The backend defines:

| Constant | Value | Meaning |
|---|---:|---|
| `MAX_RECEIVERS` | `5` | Maximum number of registered receiver entries in this backend process |
| `TIMEOUT` | `10` seconds | Maximum registration age |
| Cleanup sleep | `1` second | Delay between cleanup checks |
| Discovery radius | `110` metres | Distance threshold when both devices have coordinates |
| Sender search interval | `2` seconds | Approximate interval between `find` messages |

A background task runs after application startup. It checks the receiver dictionary every second. If `now - joined` is greater than ten seconds, it closes that receiver's WebSocket and removes the entry.

```mermaid
flowchart TD
    A["Receiver sends register"] --> B["Backend stores joined timestamp"]
    B --> C["Receiver appears in discovery results"]
    C --> D["Cleaner checks registry every second"]
    D --> E{"More than 10 seconds since joined?"}
    E -->|"No"| F["Keep entry for now"]
    F --> D
    E -->|"Yes"| G["Close receiver WebSocket"]
    G --> H["Remove receiver entry"]

    C --> I["Sender successfully sends URL"]
    I --> J["Backend closes receiver socket"]
    J --> H

    style H fill:#FEF3C7,stroke:#D97706,color:#78350F
```

The timeout is based on the original `joined` timestamp. The supplied `find` handler does not refresh that timestamp. Repeated sender searches therefore do not extend the receiver's registration lifetime.

The receiver frontend also runs a ten-second visual countdown after it receives `registered`. When that UI countdown reaches zero, it resets the page's discoverability display. The backend cleanup task separately closes and removes the registration.

## 8. WebSocket message summary

| Direction | Message | Purpose |
|---|---|---|
| Receiver → Backend | `register` | Register the receiver and its optional coordinates |
| Backend → Receiver | `registered` | Confirm registration |
| Sender → Backend | `find` | Ask for currently eligible receivers |
| Backend → Sender | `devices` | Return the current device list |
| Sender → Backend | `send` | Deliver a URL to the selected receiver |
| Backend → Receiver | `incoming` | Deliver the URL |
| Backend → Sender | `sent` | Report that the backend forwarded the URL |
| Backend → Receiver | Socket close | End the receiver connection after delivery or timeout |

The `full` response is sent by the backend when a **receiver attempts to register while the registry already contains five entries**. The sender frontend has a `full` message display branch, but the shown sender only sends `find` and `send`, so it would not normally trigger the backend's registration-limit response.

## 9. Device labels

The backend reads the WebSocket User-Agent header and uses it to create a simple label, such as:

- Chrome on Android
- Safari on iPhone
- Firefox on Desktop
- Edge on Desktop

This label helps the sender recognize which device to select. It is a basic User-Agent-based guess, not a verified device identity.

## 10. Privacy and security notes

### Location is optional

The browser asks for geolocation permission. Coordinates are used by the backend to filter receivers by approximate distance. When coordinates are missing, receivers can still be returned without a distance value.

### Important: URL fragments and guest E2EE

The sender code sends:

```javascript
url: location.href
```

`location.href` includes the URL fragment (`#...`) when one exists. PasteDB's guest E2EE flow can place a decryption key in that fragment. Therefore, when such a URL is sent using this Nearby Transfer implementation, the fragment—and potentially the decryption key—is included in the WebSocket message sent to the backend.

Do not assume the normal guest E2EE URL-fragment privacy property applies unchanged to this transfer path. A safer design should avoid sending the secret fragment through the backend and should use a separately designed protected key handoff if guest E2EE transfer is supported.

### Public-paste validation

The Transfer Page says that only public pastes can be received. However, the supplied `/ws/nearby` backend handler forwards the URL it receives and does not check whether the URL points to a public paste.

That means the public-only restriction is **not enforced by this backend handler**. It should be validated server-side if it is intended to be a security rule.

### In-memory receiver registry

`receivers` is a normal Python dictionary in the backend process. It is not shared automatically between multiple workers or server instances. If the app runs with multiple workers, a sender connected to one worker may not see a receiver registered with another worker unless shared coordination is added.

## 11. Implementation details worth knowing

Based on the supplied frontend and backend code:

- The sender creates one WebSocket when Nearby Share opens.
- The sender repeats `find` messages over that same connection about every two seconds.
- The receiver creates its WebSocket when the Transfer Page loads, before it registers.
- The receiver becomes discoverable only after sending `register`.
- The `role=receiver` query parameter is not used by the backend handler shown.
- The receiver registration expires based on `joined`; sender searches do not refresh it.
- The backend closes and removes a receiver after forwarding an incoming URL.
- The sender's `onopen` handler is assigned twice; the second assignment replaces the first. The second handler is the one that runs.
- The sender's `full` UI branch is present, but the shown sender does not send `register`, which is the action that can produce `full` in the backend.
- The shown backend does not validate that the transferred URL is public.
- The sender forwards `location.href`, including any URL fragment.

## 12. Complete flow at a glance

```mermaid
flowchart TD
    subgraph RECEIVER["RECEIVER DEVICE"]
        A["Open /transfer"] --> B["Connect WebSocket"]
        B --> C["User activates discovery"]
        C --> D["Send register"]
        D --> E["Wait as discoverable receiver"]
    end

    subgraph BACKEND["PASTEDB BACKEND"]
        F["Store receiver WebSocket + metadata"]
        G["Receive sender find message"]
        H["Check receiver registry"]
        I["Return devices response"]
        J["Receive sender send message"]
        K["Forward incoming URL"]
        L["Close and remove receiver"]
    end

    subgraph SENDER["SENDER DEVICE"]
        M["Open a paste"]
        M --> N["Click Nearby Share"]
        N --> O["Connect WebSocket"]
        O --> P["Send find message"]
        P --> Q["Receive devices response"]
        Q --> R["Select receiver"]
        R --> S["Send receiver ID + URL"]
    end

    E --> F
    P --> G
    G --> H
    H --> I
    I --> Q
    S --> J
    J --> K
    K --> E2["Receiver gets incoming URL"]
    E2 --> E3["Browser opens paste"]
    K --> L

    style E3 fill:#DCFCE7,stroke:#16A34A,color:#14532D
```

---

## Conclusion

PasteDB Nearby Transfer combines a persistent WebSocket connection, temporary receiver registration, browser geolocation, and URL forwarding.

The receiver opens the Transfer Page and deliberately becomes discoverable. The sender opens Nearby Share, keeps one WebSocket connection open, and sends repeated `find` messages through it to refresh the available device list. When the sender selects a receiver, the backend forwards the paste URL to that receiver's existing WebSocket connection. The receiver's browser then opens the URL.

**No QR code. No manual copy-paste. No messaging apps. Just nearby paste sharing.**
