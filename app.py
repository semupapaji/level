from flask import Flask, request, jsonify
import requests
import json
from google.protobuf.json_format import MessageToJson
import like_count_pb2
import uid_generator_pb2
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad
import binascii
from google.protobuf.message import DecodeError

app = Flask(__name__)

# =============================================================================
#  BACKEND FUNCTIONS (ONLY FOR FETCHING INFO)
# =============================================================================

def load_tokens(server_name):
    try:
        if server_name == "IND":
            with open("token_ind.json", "r") as f:
                tokens = json.load(f)
        elif server_name in {"BR", "US", "SAC", "NA"}:
            with open("token_br.json", "r") as f:
                tokens = json.load(f)
        else:
            with open("token_bd.json", "r") as f:
                tokens = json.load(f)
        return tokens
    except Exception as e:
        app.logger.error(f"Error loading tokens for server {server_name}: {e}")
        return None

def encrypt_message(plaintext):
    try:
        key = b'Yg&tc%DEuh6%Zc^8'
        iv = b'6oyZDr22E3ychjM%'
        cipher = AES.new(key, AES.MODE_CBC, iv)
        padded_message = pad(plaintext, AES.block_size)
        encrypted_message = cipher.encrypt(padded_message)
        return binascii.hexlify(encrypted_message).decode('utf-8')
    except Exception as e:
        app.logger.error(f"Error encrypting message: {e}")
        return None

def create_protobuf(uid):
    try:
        message = uid_generator_pb2.uid_generator()
        message.saturn_ = int(uid)
        message.garena = 1
        return message.SerializeToString()
    except Exception as e:
        app.logger.error(f"Error creating uid protobuf: {e}")
        return None

def enc(uid):
    protobuf_data = create_protobuf(uid)
    if protobuf_data is None:
        return None
    encrypted_uid = encrypt_message(protobuf_data)
    return encrypted_uid

def decode_protobuf(binary):
    try:
        items = like_count_pb2.Info()
        items.ParseFromString(binary)
        return items
    except DecodeError as e:
        app.logger.error(f"Error decoding Protobuf data: {e}")
        return None
    except Exception as e:
        app.logger.error(f"Unexpected error during protobuf decoding: {e}")
        return None

def make_request(encrypt, server_name, token):
    try:
        if server_name == "IND":
            url = "https://client.ind.freefiremobile.com/GetPlayerPersonalShow"
        elif server_name in {"BR", "US", "SAC", "NA"}:
            url = "https://client.us.freefiremobile.com/GetPlayerPersonalShow"
        else:
            url = "https://clientbp.ggblueshark.com/GetPlayerPersonalShow"
            
        edata = bytes.fromhex(encrypt)
        headers = {
            'User-Agent': "Dalvik/2.1.0 (Linux; U; Android 9; ASUS_Z01QD Build/PI)",
            'Connection': "Keep-Alive",
            'Accept-Encoding': "gzip",
            'Authorization': f"Bearer {token}",
            'Content-Type': "application/x-www-form-urlencoded",
            'Expect': "100-continue",
            'X-Unity-Version': "2018.4.11f1",
            'X-GA': "v1 1",
            'ReleaseVersion': "OB53"
        }
        response = requests.post(url, data=edata, headers=headers, verify=False)
        hex_data = response.content.hex()
        binary = bytes.fromhex(hex_data)
        decode = decode_protobuf(binary)
        return decode
    except Exception as e:
        app.logger.error(f"Error in make_request: {e}")
        return None

def get_player_info(uid, server_name):
    """
    Get player info without sending likes
    Returns: (nickname, level, likes, region)
    """
    try:
        # Load tokens
        tokens = load_tokens(server_name)
        if tokens is None:
            app.logger.error("Failed to load tokens.")
            return None, None, None, None
            
        token = tokens[0]['token']
        
        # Encrypt UID
        encrypted_uid = enc(uid)
        if encrypted_uid is None:
            app.logger.error("Encryption of UID failed.")
            return None, None, None, None
            
        # Make request
        result = make_request(encrypted_uid, server_name, token)
        if result is None:
            app.logger.error("Failed to retrieve player info.")
            return None, None, None, None
            
        # Parse response
        try:
            jsone = MessageToJson(result)
            data = json.loads(jsone)
            account_info = data.get('AccountInfo', {})
            
            nickname = account_info.get('PlayerNickname', 'Unknown')
            level = account_info.get('AccountLevel', 0)
            likes = account_info.get('Likes', 0)
            region = account_info.get('Region', server_name)
            
            return nickname, level, likes, region
            
        except Exception as e:
            app.logger.error(f"Error parsing player info: {e}")
            return None, None, None, None
            
    except Exception as e:
        app.logger.error(f"Error in get_player_info: {e}")
        return None, None, None, None

# =============================================================================
#  ROUTES
# =============================================================================

@app.route('/')
def home():
    return jsonify({
        "status": "Active",
        "message": "Free Fire Player Info API",
        "endpoints": {
            "/player": "Get player info (requires UID and server_name)"
        },
        "example": "/player?uid=123456789&server_name=IND"
    })

@app.route('/player', methods=['GET'])
def get_player():
    uid = request.args.get("uid")
    server_name = request.args.get("server_name", "").upper()
    
    # 📌 REQUIRED PARAM CHECK
    if not uid:
        return jsonify({"error": "UID is required"}), 400
    
    if not server_name:
        return jsonify({"error": "server_name is required (IND, US, BR, BD, etc.)"}), 400
    
    try:
        # Get player info
        nickname, level, likes, region = get_player_info(uid, server_name)
        
        if nickname is None:
            return jsonify({"error": "Failed to fetch player info. Please check UID and server_name."}), 404
        
        return jsonify({
            "status": "success",
            "player": {
                "nickname": nickname,
                "level": level,
                "likes": likes,
                "region": region,
                "uid": uid
            }
        })
        
    except Exception as e:
        app.logger.error(f"Error in get_player endpoint: {e}")
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)