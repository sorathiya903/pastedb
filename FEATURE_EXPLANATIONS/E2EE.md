
# 🔐 How PasteDB End-to-End Encryption Works

PasteDB performs encryption and decryption entirely in your browser. The server stores encrypted data but never decrypts your paste.

The encryption architecture uses a combination of asymmetric and symmetric cryptography, allowing PasteDB to support both guest sharing and registered-user encryption.

---

## 📚 Table of Contents

- [Overview](#-overview)
- [Account Setup](#1-account-setup)
- [Encryption Modes](#2-encryption-modes)
- [Cryptographic Technologies](#3-supported-cryptography)
- [Creating an Encrypted Paste](#4-creating-an-encrypted-paste)
- [Why Metadata Isn't Encrypted](#5-why-metadata-isnt-encrypted)
- [Retrieving an Encrypted Paste](#6-retrieving-an-encrypted-paste)
- [Sharing Unlisted Encrypted Pastes](#7-sharing-unlisted-encrypted-pastes)
- [What the Server Can and Cannot See](#8-server-visibility)
- [Security Notes](#9-security-notes)

---

## 🌐 Overview

PasteDB uses client-side encryption to protect sensitive paste content.

All encryption and decryption operations happen locally in the browser using the native Web Crypto API.

```mermaid
flowchart TD
    A["👤 User"] --> B["🌐 Browser"]
    B --> C["🔒 Client-side Encryption"]
    C --> D["📦 Encrypted Data"]
    D --> E["☁️ PasteDB Server"]
    E --> F[("🗄️ Database")]

    F --> G["📥 Retrieve Encrypted Data"]
    G --> B
    B --> H["🔓 Client-side Decryption"]
    H --> I["📄 Original Content"]

    style C fill:#1e3a8a,stroke:#3b82f6,color:#fff
    style E fill:#312e81,stroke:#8b5cf6,color:#fff
    style H fill:#065f46,stroke:#10b981,color:#fff
```

<details>
<summary>💡 What does client-side encryption mean?</summary>

Client-side encryption means the browser encrypts the content before sending it to the server.

The server receives and stores encrypted data. Decryption happens locally in the browser when an authorized user has the required encryption key.

</details>

---

## 1. 👤 Account Setup

When a registered user sets up their encryption account, PasteDB performs the following operations in the browser.

### Account initialization workflow

```mermaid
flowchart TD
    A["👤 New Account"] --> B["Generate RSA Key Pair"]
    B --> C["Generate Random Account KEK"]
    C --> D["Encrypt KEK with RSA Public Key"]
    D --> E["Upload Public Key + Encrypted KEK"]
    E --> F["☁️ PasteDB Server"]

    B --> G["Store RSA Private Key in IndexedDB"]
    C --> H["Store Plaintext accountKEK in IndexedDB"]

    style B fill:#1e3a8a,stroke:#3b82f6,color:#fff
    style F fill:#312e81,stroke:#8b5cf6,color:#fff
    style G fill:#065f46,stroke:#10b981,color:#fff
    style H fill:#065f46,stroke:#10b981,color:#fff
```

### What happens during setup?

<details>
<summary>1. Generate an RSA key pair</summary>

The browser generates an RSA public/private key pair.

- The public key is uploaded to the PasteDB server.
- The private key is stored locally in IndexedDB.

</details>

<details>
<summary>2. Generate the Account KEK</summary>

A random Key Encryption Key (KEK) is generated in the browser.

The plaintext KEK is stored locally in IndexedDB under `accountKEK`.

</details>

<details>
<summary>3. Protect the KEK</summary>

The KEK is encrypted using the user's RSA public key.

The encrypted KEK is uploaded to the server, allowing the browser to recover it later using the locally stored RSA private key when needed.

</details>

### Account key storage

| Location | Stored information |
|---|---|
| Browser IndexedDB | RSA private key |
| Browser IndexedDB | Plaintext accountKEK |
| PasteDB Server | RSA public key |
| PasteDB Server | Encrypted KEK |

---

## 2. 🔑 Encryption Modes

PasteDB supports two encryption modes.

```mermaid
flowchart TD
    A["Create Encrypted Paste"] --> B{"User Type?"}

    B --> C["Guest User"]
    B --> D["Registered User"]

    C --> E["Generate Random PEK"]
    E --> F["Encrypt Paste Content"]
    F --> G["Place PEK in URL Fragment"]

    D --> H["Load Account KEK"]
    H --> I["Generate New Random PEK"]
    I --> J["Encrypt Paste Content"]
    J --> K["Encrypt PEK Using Account KEK"]

    G --> L["Share Encrypted Paste"]
    K --> M["Upload Encrypted PEK"]
    M --> L

    style C fill:#1e3a8a,stroke:#3b82f6,color:#fff
    style D fill:#312e81,stroke:#8b5cf6,color:#fff
    style L fill:#065f46,stroke:#10b981,color:#fff
```

### 👤 Guest Users

Guest users do not require account encryption keys.

- A random PEK (Paste Encryption Key) is generated.
- The PEK encrypts the paste.
- The PEK is placed inside the URL fragment (`#`).
- Recipients use the key locally to decrypt the paste.

<details>
<summary>🔍 Why use a URL fragment?</summary>

URL fragments are processed by the browser and are not included in normal HTTP requests to the server.

This allows the recipient's browser to obtain the PEK without sending it to the PasteDB backend through the paste retrieval request.

Anyone who obtains the complete shared URL, including its fragment, can access the key.

</details>

### 👤 Registered Users

Registered users use an account-level KEK to protect individual paste encryption keys.

- A separate random PEK is generated for every encrypted paste.
- The PEK encrypts the paste content.
- The PEK is encrypted using the account KEK.
- The encrypted PEK is uploaded with the encrypted paste data.

<details>
<summary>🔍 Why use a separate PEK for every paste?</summary>

Each encrypted paste receives its own randomly generated 256-bit AES key.

The account KEK protects these individual paste keys rather than directly encrypting all paste content.

</details>

---

## 3. 🧪 Supported Cryptography

PasteDB uses browser-native cryptographic functionality.

| Technology | Purpose |
|---|---|
| RSA-OAEP (4096-bit) | Encrypts the Account KEK during account setup |
| SHA-256 | Hash function used by RSA-OAEP |
| AES-256-GCM | Encrypts paste data and PEKs |
| PEK | Random 256-bit key generated for each encrypted paste |
| KEK | Account-level key used to encrypt registered users' PEKs |
| Web Crypto API | Performs cryptographic operations locally |
| Secure Random Generator | Generates cryptographically secure keys and initialization vectors |

### Encryption hierarchy

```mermaid
flowchart TD
    A["RSA Public Key"] --> B["Encrypt Account KEK"]
    B --> C["Encrypted KEK Stored on Server"]

    D["Account KEK"] --> E["Encrypt Individual PEK"]
    E --> F["Encrypted PEK"]

    G["Random 256-bit PEK"] --> H["Encrypt Title"]
    G --> I["Encrypt Content"]
    G --> J["Encrypt Images URL Array"]

    F --> K["Stored with Encrypted Paste"]
    H --> K
    I --> K
    J --> K

    style G fill:#1e3a8a,stroke:#3b82f6,color:#fff
    style D fill:#312e81,stroke:#8b5cf6,color:#fff
    style K fill:#065f46,stroke:#10b981,color:#fff
```

---

## 4. 📝 Creating an Encrypted Paste

When a user creates an encrypted paste, the browser performs the encryption before uploading the data.

### Creation workflow

```mermaid
flowchart TD
    A["📝 User Creates Paste"] --> B["Generate Random PEK"]
    B --> C["Encrypt Title"]
    B --> D["Encrypt Content"]
    B --> E["Encrypt Images URL Array"]

    C --> F["Encrypted Paste Data"]
    D --> F
    E --> F

    B --> G["Encrypt PEK Using Account KEK"]
    G --> H["Encrypted PEK"]

    F --> I["Combine Encrypted Data + Metadata"]
    H --> I

    I --> J["Upload to PasteDB Backend"]
    J --> K[("MongoDB")]

    style B fill:#1e3a8a,stroke:#3b82f6,color:#fff
    style J fill:#312e81,stroke:#8b5cf6,color:#fff
    style K fill:#065f46,stroke:#10b981,color:#fff
```

### What does the server receive?

- Encrypted title
- Encrypted content
- Encrypted images URL array
- Encrypted PEK
- Paste metadata

<details>
<summary>🔍 What is the PEK responsible for?</summary>

The Paste Encryption Key (PEK) is the individual AES-256 key used to encrypt the paste's protected fields.

For registered users, the PEK itself is encrypted using the account KEK before being uploaded.

</details>

---

## 5. 📋 Why Metadata Isn't Encrypted

PasteDB encrypts the following:

- Paste title
- Paste content
- Images URL array

However, some metadata remains readable by the server.

The server needs this information to provide application functionality such as:

- Syntax highlighting
- Visibility rules
- Timestamps
- Ownership
- Expiration
- Searching
- Other application features

<details>
<summary>💡 Why not encrypt everything?</summary>

Some application features require the backend to access specific metadata.

Keeping this information available allows PasteDB to continue providing its core functionality while protecting the actual paste content.

</details>

---

## 6. 📥 Retrieving an Encrypted Paste

When a user opens an encrypted paste, the browser retrieves the encrypted data and performs decryption locally.

### Retrieval workflow

```mermaid
flowchart TD
    A["📥 Download Encrypted Paste"] --> B{"Encryption Mode?"}

    B -->|Registered User| C["Load accountKEK from IndexedDB"]
    B -->|Guest / Shared| D["Read PEK from URL Fragment"]

    C --> E["Decrypt Encrypted PEK"]
    D --> F["Obtain PEK"]

    E --> F

    F --> G["Decrypt Title"]
    F --> H["Decrypt Content"]
    F --> I["Decrypt Images URL Array"]

    G --> J["📄 Display Original Paste"]
    H --> J
    I --> J

    style C fill:#312e81,stroke:#8b5cf6,color:#fff
    style D fill:#1e3a8a,stroke:#3b82f6,color:#fff
    style F fill:#065f46,stroke:#10b981,color:#fff
    style J fill:#065f46,stroke:#10b981,color:#fff
```

### Registered users

1. Download the encrypted paste.
2. Load `accountKEK` from IndexedDB.
3. Decrypt the encrypted PEK using the account KEK.
4. Use the recovered PEK to decrypt the paste fields.
5. Display the original content in the browser.

### Guest and shared pastes

1. Download the encrypted paste.
2. Read the PEK from the URL fragment.
3. Use the PEK to decrypt the paste fields.
4. Display the original content in the browser.

<details>
<summary>🔍 Does the server perform decryption?</summary>

No. The server provides the encrypted data. The browser performs the key recovery and content decryption locally.

</details>

---

## 7. 🔗 Sharing Unlisted Encrypted Pastes

For unlisted encrypted pastes, the PEK is appended to the URL fragment.

Example:

```text
https://pastedb.netlify.app/paste/abc123#PEK
```

The URL fragment is processed by the browser and is not included in normal HTTP requests.

### Sharing workflow

```mermaid
flowchart TD
    A["Create Encrypted Paste"] --> B["Generate PEK"]
    B --> C["Encrypt Paste Content"]
    C --> D["Upload Encrypted Paste"]
    B --> E["Append PEK to URL Fragment"]
    D --> F["Generate Shareable URL"]
    E --> F
    F --> G["Share URL with Recipient"]
    G --> H["Recipient Browser Reads Fragment"]
    H --> I["Decrypt Paste Locally"]

    style B fill:#1e3a8a,stroke:#3b82f6,color:#fff
    style F fill:#312e81,stroke:#8b5cf6,color:#fff
    style I fill:#065f46,stroke:#10b981,color:#fff
```

<details>
<summary>⚠️ Important sharing consideration</summary>

Anyone with access to the complete shared URL, including its fragment, can obtain the PEK and decrypt that shared paste.

Treat the complete URL as sensitive information.

</details>

---

## 8. 👁️ What Can the Server See?

Client-side encryption protects the plaintext content and encryption keys from the server.

### Server visibility

| Information | Server Access |
|---|---|
| Encrypted title | ✅ Yes |
| Encrypted content | ✅ Yes |
| Encrypted images URL array | ✅ Yes |
| Encrypted PEK | ✅ Yes |
| RSA public key | ✅ Yes |
| Encrypted Account KEK | ✅ Yes |
| Plaintext title | ❌ No |
| Plaintext content | ❌ No |
| Plaintext image URLs | ❌ No |
| Plaintext KEK | ❌ No |
| Plaintext PEK | ❌ No, except when intentionally shared through the URL fragment |
| RSA private key | ❌ No |

### Visual representation

```mermaid
flowchart TD
    A["PasteDB Server"]

    A --> B["📦 Encrypted Data"]
    A --> C["📋 Readable Metadata"]
    A --> D["🔐 Encrypted Keys"]

    E["User Browser"]

    E --> F["🔑 Plaintext Keys"]
    E --> G["📄 Plaintext Content"]

    style A fill:#312e81,stroke:#8b5cf6,color:#fff
    style B fill:#065f46,stroke:#10b981,color:#fff
    style D fill:#065f46,stroke:#10b981,color:#fff
    style F fill:#1e3a8a,stroke:#3b82f6,color:#fff
    style G fill:#1e3a8a,stroke:#3b82f6,color:#fff
```

---

## 9. 🛡️ Security Notes

- 🔒 Encryption and decryption happen entirely in the browser.
- 🚫 The server does not receive plaintext encryption keys.
- 🔑 Every encrypted paste receives a fresh random 256-bit PEK.
- 🌐 URL fragments are used to share guest paste keys.
- ⚠️ Anyone possessing a shared URL containing the PEK can decrypt that paste.
- 📱 Encryption keys are stored locally in IndexedDB for registered users.
- 🗝️ If all local encryption keys and trusted-device copies are lost, encrypted data cannot be recovered.

---

## 🔐 Summary

PasteDB uses browser-side cryptography to protect encrypted pastes.

The browser generates encryption keys, encrypts content, and decrypts it when needed. The PasteDB server stores encrypted content and the metadata required for application functionality, but does not have access to the plaintext title, content, or image URLs.

**Your browser encrypts. Your browser decrypts. PasteDB stores the encrypted data.**

---

<div align="center">

### 🔐 Ready to try it?

[Create an Encrypted Paste](https://pastedb.netlify.app)

[← Back to PasteDB](../README.md)

</div>
