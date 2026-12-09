from fastapi import APIRouter, Response, HTTPException, Request, Depends
from pydantic import BaseModel
from fastapi.responses import JSONResponse
from google.oauth2 import id_token
from google.auth.transport import requests
from bson.objectid import ObjectId
from jose import jwt
from datetime import datetime, timedelta, timezone
import os

from pymongo import MongoClient
import httpx
from jose import jwk

AUTH0_DOMAIN = os.getenv("AUTH0_DOMAIN")
AUTH0_CLIENT_ID = os.getenv("AUTH0_CLIENT_ID")

router = APIRouter()

client = MongoClient(os.getenv("MONGO_URI"))
db = client["pasteDB"]
users_collection = db["users"]
pastes_collection = db["pastes"]
devices_collection = db["devices"]
transfers_collection = db["transfers"]
api_keys_collection = db["api_keys"]


GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = "HS256"

class Auth0Login(BaseModel):
    token: str
    
class GoogleLogin(BaseModel):
    token: str

from pydantic import BaseModel
import secrets

class CreateTransfer(BaseModel):
    device_id: str
    encrypted_kek: str


class CompleteTransfer(BaseModel):
    transfer_id: str

@router.post("/auth/auth0")
async def auth0_auth(data: Auth0Login, response: Response):

    if not AUTH0_DOMAIN or not AUTH0_CLIENT_ID:
        raise HTTPException(500, "Auth0 not configured")

    issuer = f"https://{AUTH0_DOMAIN}/"
    jwks_url = f"{issuer}.well-known/jwks.json"

    try:
        # Read token header to identify signing key
        header = jwt.get_unverified_header(data.token)

        if header.get("alg") != "RS256":
            raise HTTPException(401, "Invalid token algorithm")

        # Retrieve Auth0 public signing keys
        async with httpx.AsyncClient(timeout=10) as client:
            result = await client.get(jwks_url)
            result.raise_for_status()
            jwks = result.json()

        signing_key = next(
            (
                key for key in jwks["keys"]
                if key["kid"] == header.get("kid")
            ),
            None
        )

        if not signing_key:
            raise HTTPException(401, "Invalid signing key")

        public_key = jwk.construct(signing_key).to_pem().decode("utf-8")

        # Verify signature, audience, issuer and expiry
        user_data = jwt.decode(
            data.token,
            public_key,
            algorithms=["RS256"],
            audience=AUTH0_CLIENT_ID,
            issuer=issuer
        )

        email = user_data.get("email")
        name = user_data.get("name") or email
        picture = user_data.get("picture")
        auth0_sub = user_data.get("sub")

        if not email or not auth0_sub:
            raise HTTPException(401, "Missing account information")

        if user_data.get("email_verified") is not True:
            raise HTTPException(403, "Please verify your email first")

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(401, "Invalid Auth0 token")

    email_key = email.replace(".", "_")

    # Find or create the existing PasteDB user
    users_collection.update_one(
        {"email_key": email_key},
        {
            "$set": {
                "email": email,
                "name": name,
                "picture": picture,
                "auth0_sub": auth0_sub
            },
            "$setOnInsert": {
                "pastes": [],
                "created_at": datetime.now(timezone.utc)
            }
        },
        upsert=True
    )

    # Generate the SAME PasteDB JWT
    payload = {
        "email": email,
        "email_key": email_key,
        "name": name,
        "picture": picture,
        "exp": datetime.now(timezone.utc) + timedelta(days=7)
    }

    token = jwt.encode(
        payload,
        SECRET_KEY,
        algorithm=ALGORITHM
    )

    # Set the SAME PasteDB session cookie
    response.set_cookie(
        key="session",
        value=token,
        httponly=True,
        secure=True,
        samesite="none",
        max_age=60 * 60 * 24 * 7
    )

    return {
        "status": "success"
    }
# ---------------- GOOGLE LOGIN ----------------
@router.post("/auth/google")
async def google_auth(data: GoogleLogin, response: Response):

    user_data = id_token.verify_oauth2_token(
        data.token,
        requests.Request(),
        GOOGLE_CLIENT_ID
    )

    email = user_data["email"]
    name = user_data["name"]
    picture = user_data.get("picture")

    email_key = email.replace(".", "_")

    payload = {
        "email": email,
        "email_key": email_key,
        "name": name,
        "picture": picture,
        "exp": datetime.now(timezone.utc) + timedelta(days=7)
    }

    token = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

    # save/update user
    result = users_collection.update_one(
    {"email_key": email_key},
    {
        "$set": {
            "email": email,
            "name": name,
            "picture": picture
        },
        "$setOnInsert": {
            "pastes": [],
            "created_at": datetime.now(timezone.utc)
        }
    },    upsert=True)

    new_user = result.upserted_id is not None

    first_device = (
        devices_collection.count_documents(
            {"email": email}
        ) == 0
        )
    
    response.set_cookie(
        key="session",
        value=token,
        httponly=True,
        secure=True,
        samesite="none",
        max_age=60 * 60 * 24 * 7
    )

    return {
        "status": "success",
        "new_user": new_user,
        "first_device": first_device
    }

# ---------------- AUTH DEPENDENCY ----------------

def get_current_user(request: Request):

    # ==========================================
    # 1. NORMAL WEB LOGIN — session cookie
    # ==========================================
    token = request.cookies.get("session")

    if token:
        payload = decode_token(token)

        if not payload:
            raise HTTPException(
                status_code=401,
                detail="Invalid token"
            )

        user = users_collection.find_one({
            "email": payload.get("email")
        })

        if not user:
            raise HTTPException(
                status_code=401,
                detail="User not found"
            )

        return payload

    # ==========================================
    # 2. CLI / SDK — API KEY
    # ==========================================

    # SDK already sends x-api-key
    api_key = request.headers.get("x-api-key")

    # Your unchanged SDK also sends:
    # Authorization: Bearer <api_key>
    if not api_key:

        authorization = request.headers.get(
            "Authorization"
        )

        if authorization and authorization.startswith(
            "Bearer "
        ):
            api_key = authorization[7:].strip()

    # No authentication at all
    if not api_key:
        raise HTTPException(
            status_code=401,
            detail="Not authenticated"
        )

    # ==========================================
    # Find API key
    # ==========================================

    key_doc = api_keys_collection.find_one({
        "api_key": api_key
    })

    if not key_doc:
        raise HTTPException(
            status_code=401,
            detail="Invalid API key"
        )

    # ==========================================
    # Find the owner of the API key
    # ==========================================

    email = key_doc.get("email")

    if not email:
        raise HTTPException(
            status_code=401,
            detail="API key has no associated user"
        )

    user = users_collection.find_one({
        "email": email
    })

    if not user:
        raise HTTPException(
            status_code=401,
            detail="User not found"
        )

    # ==========================================
    # Return user-like payload
    # ==========================================

    return {
        "email": email,
        "name": user.get("name", "User"),
        "picture": user.get("picture", ""),
        "api_key": api_key
        }
def decode_token(token: str):
    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )
        return payload

    except:
        return None


@router.post("/logout")
async def logout():

    response = JSONResponse({
        "message": "Logged out"
    })

    response.delete_cookie(
        key="session",
        httponly=True,
        secure=True,
        samesite="none"
    )

    return response

def get_optional_user(request: Request):

    token = request.cookies.get("session")

    if not token:
        return None

    return decode_token(token)


@router.delete("/delete-account")
async def delete_account(
    user = Depends(get_current_user)
):

    user_email = user.get("email")
    email_key = user_email.replace(".", "_")

    if not user_email:
        raise HTTPException(401, "Invalid token")

    # delete all user pastes
    db.pastes.delete_many({
        "user_email_key": email_key
    })
    
    db.devices.delete_many({
    "email": user_email
})


    # delete user
    db.users.delete_one({
        "email": user_email
    })

    # delete api keys also
    db.api_keys.delete_many({
        "email": user_email
    })

    response = JSONResponse({
        "message": "Account deleted"
    })

    response.delete_cookie(
        key="session",
        httponly=True,
        secure=True,
        samesite="none"
    )

    return response

@router.get("/p/{paste_id}")
async def get_paste(
    paste_id: str,
    request: Request
):
    try:
        paste = None

        # SEARCH BY OBJECT ID
        if ObjectId.is_valid(paste_id):
            paste = pastes_collection.find_one({
                "_id": ObjectId(paste_id)
            })

        # SEARCH BY CUSTOM ID
        if not paste:
            paste = pastes_collection.find_one({
                "custom_id": paste_id
            })

        # NOT FOUND
        if not paste:
            raise HTTPException(
                status_code=404,
                detail="Paste not found"
            )

        # PRIVATE CHECK
        if paste.get("visibility") == "private":

            token = request.cookies.get("session")

            if not token:
                raise HTTPException(
                    status_code=404,
                    detail="Paste not found"
                )

            payload = decode_token(token)

            if not payload:
                raise HTTPException(
                    status_code=401,
                    detail="Invalid token"
                )

            current_email_key = (
                payload["email"].replace(".", "_")
            )

            if current_email_key != paste.get("user_email_key"):
                raise HTTPException(
                    status_code=404,
                    detail="Paste not found"
                )

                    # EDIT ACCESS CHECK
        if request.query_params.get("edit") == "true":

            token = request.cookies.get("session")

            if not token:
                raise HTTPException(
                    status_code=401,
                    detail="Authentication required"
                )

            payload = decode_token(token)

            if not payload:
                raise HTTPException(
                    status_code=401,
                    detail="Invalid token"
                )

            current_email_key = payload["email"].replace(".", "_")

            if current_email_key != paste.get("user_email_key"):
                raise HTTPException(
                    status_code=403,
                    detail="You are not allowed to edit this paste"
                )

            # Authorized owner: return paste contents
            mongo_id = paste["_id"]
            paste["_id"] = str(mongo_id)

            paste.pop("password", None)
            paste["password"] = bool(
                paste.get("password")
            )

            return paste

        # CHECK PASSWORD
        has_password = bool(paste.get("password"))
        if paste.get("pattern"):
            return {
                "pattern": True    }

        # ANALYTICS
        # Protected pastes are counted after successful verification.
        if not has_password:

            now = datetime.now(
                timezone.utc
            ).timestamp()

            visitor_data = {
                "ip": request.client.host if request.client else "Unknown",
                "timestamp": now,
                "user_agent": request.headers.get(
                    "user-agent",
                    "Unknown"
                )
            }

            pastes_collection.update_one(
                {"_id": paste["_id"]},
                {
                    "$inc": {
                        "analytics.views": 1
                    },
                    "$push": {
                        "analytics.visitors": visitor_data
                    },
                    "$set": {
                        "analytics.last_viewed": now
                    }
                }
            )

        # SERIALIZATION
        mongo_id = paste["_id"]
        paste["_id"] = str(mongo_id)

        # REMOVE PASSWORD HASH
        paste.pop("password", None)

        # SEND PASSWORD STATUS
        paste["password"] = has_password

        # HIDE CONTENT IF PASSWORD PROTECTED
        if has_password:
            return {"password":True}

        paste["password"] = False

        # BURN AFTER READ
        # Only unprotected pastes are deleted here.
        if paste.get("burn_after_read") and not has_password:

            pastes_collection.delete_one({
                "_id": mongo_id
            })

            users_collection.update_one(
                {
                    "email_key": paste.get("user_email_key")
                },
                {
                    "$pull": {
                        "pastes": str(mongo_id)
                    }
                }
            )

        return paste

    except HTTPException:
        raise

    except Exception:
        print("GET PASTE ERROR:")
        print(traceback.format_exc())

        raise HTTPException(
            status_code=500,
            detail="Internal server error"
        )
@router.get("/auth/me")
async def get_me(user = Depends(get_current_user)):
    db_user = users_collection.find_one(
        {"email": user.get("email")},
        {"_id": 0, "pastes": 0}  # hide _id and pastes array
    )
    
    if not db_user:
        raise HTTPException(404, "User not found")
    
    return {
        "email": db_user["email"],
        "name": db_user["name"],
        "picture": db_user.get("picture"),
        "created_at": db_user.get("created_at")
    }

class DeviceRegister(BaseModel):
    device_id: str
    device_name: str
    public_key: str
    encrypted_kek: str | None = None

@router.post("/device/register")
async def register_device(
    data: DeviceRegister,
    user=Depends(get_current_user)
):

    email = user["email"]
    email_key = email.replace(".", "_")
    existing = devices_collection.find_one({
        "email": email,
        "device_id": data.device_id
    })

    if existing:
        
        return {
            "status": "already_registered",
            "approved": existing["approved"],
            "generate_kek": False
        }
   
    approved = (
        devices_collection.count_documents(
            {"email": email}
        ) == 0
        )

    devices_collection.insert_one({
    "email": email,
    "email_key": email_key,

    "device_id": data.device_id,
    "device_name": data.device_name,
    "public_key": data.public_key,
    "encrypted_kek": data.encrypted_kek,

    "approved" : approved,
    "created_at": datetime.now(timezone.utc),

    "last_seen": datetime.now(timezone.utc)
    })
    
    return {
    "status": "success",
    "approved": approved,
    "generate_kek":approved
        }

@router.get("/device/keys")
async def get_device_keys(
    user=Depends(get_current_user)
):

    email = user["email"]

    devices = list(
        devices_collection.find(
            {
                "email": email,
                
            },
            {
                "_id": 0
            }
        )
    )

    return {
        "devices": devices
        }


@router.post("/device/create-transfer")
async def create_transfer(
    data: CreateTransfer,
    user=Depends(get_current_user)
):
    email = user["email"]

    device = devices_collection.find_one({
        "email": email,
        "device_id": data.device_id,
        "approved": False
    })

    if not device:
        raise HTTPException(
            404,
            "Pending device not found"
        )

    transfer_id = secrets.token_urlsafe(16)

    transfers_collection.insert_one({
        "transfer_id": transfer_id,
        "email": email,
        "device_id": data.device_id,
        "encrypted_kek": data.encrypted_kek,
        "created_at": datetime.now(timezone.utc),
        "expires_at": datetime.now(timezone.utc)
                      + timedelta(minutes=5),
        "used": False
    })

    return {
        "transfer_id": transfer_id,
        "expires_in": 300
    }

@router.get("/device/transfer/{transfer_id}")
async def get_transfer(
    transfer_id: str
):
    transfer = transfers_collection.find_one({
        "transfer_id": transfer_id
    })

    if not transfer:
        raise HTTPException(
            404,
            "Transfer not found"
        )

    if transfer["used"]:
        raise HTTPException(
            400,
            "Transfer already used"
        )

    

    if transfer["expires_at"] < datetime.utcnow():
        transfers_collection.delete_one({
            "_id": transfer["_id"]
        })

        raise HTTPException(
            400,
            "Transfer expired"
        )

    return {
        "device_id": transfer["device_id"],
        "encrypted_kek": transfer["encrypted_kek"]
    }

@router.post("/device/complete-transfer")
async def complete_transfer(
    data: CompleteTransfer
):
    transfer = transfers_collection.find_one({
        "transfer_id": data.transfer_id
    })

    if not transfer:
        raise HTTPException(
            404,
            "Transfer not found"
        )

    if transfer["used"]:
        raise HTTPException(
            400,
            "Already used"
        )

    

    if transfer["expires_at"] < datetime.utcnow():
        transfers_collection.delete_one({
            "_id": transfer["_id"]
        })

        raise HTTPException(
            400,   "Transfer expired"   )
        
    devices_collection.update_one(
        {
            "email": transfer["email"],
            "device_id": transfer["device_id"]
        },
        {
            "$set": {
                "approved": True,
                "encrypted_kek": transfer["encrypted_kek"]
            }
        }
    )

    transfers_collection.delete_one({
        "_id": transfer["_id"]
    })

    return {
        "status": "approved"
    }

