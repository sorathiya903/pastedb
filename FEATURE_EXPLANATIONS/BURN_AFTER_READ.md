# 🔥 How PasteDB Burn After Read Works

PasteDB's **Burn After Read** feature allows you to share sensitive notes, temporary passwords, or one-time secrets that automatically self-destruct immediately after being viewed.

Once a recipient opens the paste and reads its content, PasteDB permanently deletes the record from the database—ensuring the link can never be opened a second time.

---

## 📚 Table of Contents

- [Overview](#-overview)
- [1. Creating a Burn-After-Read Paste](#1-creating-a-burn-after-read-paste)
- [2. The First View & Destruction Flow](#2-the-first-view--destruction-flow)
- [3. Handling Subsequent Visits](#3-handling-subsequent-visits)
- [4. Combining with End-to-End Encryption](#4-combining-with-end-to-end-encryption)
- [5. Edge Cases & Link Previews](#5-edge-cases--link-previews)
- [6. Security & Privacy Notes](#6-security--privacy-notes)

---

## 🌐 Overview

Unlike standard pastes that remain available indefinitely or expire after a fixed timer, a Burn-After-Read paste has a **single-view lifecycle**.

The server tracks the paste's burn flag and immediately purges the paste upon the first successful retrieval.

```mermaid
flowchart TD
    A["✍️ Author Creates Paste"] --> B["🔥 Enables 'Burn After Read'"]
    B --> C["☁️ Saved to PasteDB Database"]
    C --> D["🔗 Author Shares Unique Link"]

    D --> E["👤 Recipient Opens Link (View #1)"]
    E --> F["📄 Server Delivers Paste Content"]
    F --> G["💥 Server Immediately Deletes Paste"]

    G --> H["🚫 Anyone Opens Link Again (View #2+)"]
    H --> I["❌ 404 Not Found / Burned"]

    style B fill:#7f1d1d,stroke:#ef4444,color:#fff
    style C fill:#312e81,stroke:#8b5cf6,color:#fff
    style G fill:#991b1b,stroke:#f87171,color:#fff
    style I fill:#1f2937,stroke:#6b7280,color:#fff
```

<details>
<summary>💡 How is this different from a timed expiration?</summary>

A timed expiration deletes a paste after a set duration (e.g., 10 minutes or 1 hour), regardless of whether anyone opened it or how many people viewed it.

**Burn After Read** is triggered by access: it waits until the intended recipient opens the link, delivers the content once, and immediately destroys the paste so no one else—not even the original author—can retrieve it again.

</details>

---

## 1. ✍️ Creating a Burn-After-Read Paste

When creating a paste, toggling the **Burn After Read** option attaches a self-destruct flag to the paste record before it is stored.

### Creation workflow

```mermaid
flowchart TD
    A["📝 Enter Paste Content"] --> B["🔥 Toggle 'Burn After Read'"]
    B --> C{"Encryption Enabled?"}

    C -->|"Yes"| D["🔒 Encrypt Content Locally in Browser"]
    C -->|"No"| E["📄 Prepare Standard Payload"]

    D --> F["📤 Upload Payload + burnAfterRead: true"]
    E --> F

    F --> G[("🗄️ Stored in Database")]
    G --> H["🔗 Generate One-Time Share URL"]

    style B fill:#7f1d1d,stroke:#ef4444,color:#fff
    style D fill:#1e3a8a,stroke:#3b82f6,color:#fff
    style G fill:#312e81,stroke:#8b5cf6,color:#fff
```

### What happens at creation?

- The paste is stored with its `burn` flag active.
- Viewing the paste in your own dashboard or previewing the link counts as a view—so the link must be shared directly with the recipient untouched.

---

## 2. 💥 The First View & Destruction Flow

When the recipient opens the paste URL, the PasteDB backend performs an atomic **fetch-and-delete** operation.

### Retrieval and deletion workflow

```mermaid
flowchart TD
    A["👤 Recipient Requests Paste URL"] --> B["☁️ PasteDB Backend Queries Database"]
    B --> C{"Paste Exists?"}

    C -->|"No"| D["❌ Return 'Paste Not Found'"]
    C -->|"Yes"| E{"Is Burn-After-Read?"}

    E -->|"No"| F["📄 Return Paste Normally"]
    E -->|"Yes"| G["🗑️ Delete Record from Database"]

    G --> H["📤 Send Final Copy to Recipient Browser"]
    H --> I["🖥️ Render Content on Screen"]

    style E fill:#7f1d1d,stroke:#ef4444,color:#fff
    style G fill:#991b1b,stroke:#f87171,color:#fff
    style I fill:#065f46,stroke:#10b981,color:#fff
```

### Why delete before or during delivery?

- **Zero Residual Storage:** As soon as the payload is handed off to the recipient's browser, the database document is permanently wiped.
- **No Recovery:** Because it is a hard delete rather than a soft archive, there is no trash bin or undo state on the server.

<details>
<summary>⚠️ What happens if the recipient refreshes the page?</summary>

Because the server deletes the paste during the initial request, refreshing the browser tab will trigger a new request to the server—which will return a **Not Found / Already Burned** message.

Recipients should copy or save any needed information before closing or refreshing the tab.

</details>

---

## 3. 🚫 Handling Subsequent Visits

Once burned, the paste URL becomes permanently dead.

| Attempt | Who Opens It | Server Response | Result |
|---|---|---|---|
| **1st Visit** | Intended Recipient | `200 OK` + Paste Data | Content is displayed; record is deleted |
| **2nd Visit** | Recipient refreshes tab | `404 Not Found` | Shows unavailable/expired state |
| **3rd Visit** | Unauthorized third party | `404 Not Found` | Link is completely useless |

<details>
<summary>🔍 Can this detect if a link was intercepted?</summary>

Yes. If you send a Burn-After-Read link to a friend and they tell you the link says **"Not Found"** on their very first click, it means something (or someone) already opened the link before they did.

</details>

---

## 4. 🔐 Combining with End-to-End Encryption

Burn After Read works seamlessly alongside PasteDB's **End-to-End Encryption (E2EE)** for maximum zero-knowledge security.

```mermaid
flowchart TD
    A["🔒 Browser Encrypts Paste with Random PEK"] --> B["🔥 Upload Ciphertext + burnAfterRead: true"]
    B --> C["🔗 Share URL with #PEK Fragment"]
    C --> D["👤 Recipient Opens URL"]
    D --> E["☁️ Server Returns Ciphertext & Burns Record"]
    E --> F["🔓 Recipient Browser Decrypts Locally"]

    style A fill:#1e3a8a,stroke:#3b82f6,color:#fff
    style E fill:#991b1b,stroke:#f87171,color:#fff
    style F fill:#065f46,stroke:#10b981,color:#fff
```

When both features are used together:
1. The server **never sees** the plaintext content (protected by E2EE).
2. The server **destroys the ciphertext** immediately after the first download (protected by Burn After Read).

---

## 5. 🤖 Edge Cases & Link Previews

Many messaging apps (such as WhatsApp, Discord, Slack, or Telegram) automatically visit shared URLs in the background to generate link preview cards.

- **Social Bots & Crawlers:** PasteDB serves static OpenGraph metadata for link previews without triggering the paste content fetch endpoint, preventing automated link-preview bots from accidentally burning your paste before a human opens it.
- **In-App Browsers:** Opening the link inside an in-app browser (like Instagram or Gmail) and then choosing *"Open in Chrome/Safari"* counts as two separate page loads—the second load will fail because the first one already burned the paste.

<details>
<summary>💡 Best practice when sharing sensitive links</summary>

Advise your recipient to open the link directly in their primary browser and copy the contents immediately before navigating away or switching apps.

</details>

---

## 6. 🛡️ Security & Privacy Notes

- 🔥 **Single-Use Guarantee:** Pastes are permanently removed from the database upon first retrieval.
- 🔐 **E2EE Compatible:** Works with client-side encryption so neither the database nor logs ever retain readable secrets.
- 📱 **Client-Side Caveat:** Once delivered to the recipient's screen, PasteDB cannot prevent the recipient from taking a screenshot or copying the text locally.

---

## 🔥 Summary

PasteDB Burn After Read ensures sensitive information doesn't linger online after it has served its purpose.

By coupling single-request database deletion with optional browser-side encryption, your secrets are read once and gone forever.

**Share once. Read once. Gone forever.**

---

<div align="center">

### 🔥 Ready to try it?

[Create a Burn-After-Read Paste](https://pastedb.netlify.app/create)

[← Back to PasteDB](../README.md)

</div>
