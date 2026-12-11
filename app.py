import json
import base64
from urllib.parse import quote

import requests
from flask import Flask, request, jsonify

app = Flask(__name__, static_folder='.', static_url_path='')


@app.after_request
def add_cors(response):
    response.headers['Access-Control-Allow-Origin'] = '*'
    return response


def fetch_image_as_base64(url):
    """下载纹理并转为 data URL，避免前端 Canvas 跨域污染"""
    if not url:
        return None
    try:
        resp = requests.get(url, timeout=10)
        if resp.status_code == 200:
            ct = resp.headers.get('Content-Type', 'image/png')
            b64 = base64.b64encode(resp.content).decode('utf-8')
            return f"data:{ct};base64,{b64}"
    except Exception:
        pass
    return None


@app.route('/api/lookup')
def lookup():
    username = request.args.get('username', '').strip()
    if not username:
        return jsonify({'success': False, 'error': '请输入玩家名称'})

    # 1. 用户名 -> UUID
    try:
        r = requests.get(
            f'https://api.mojang.com/users/profiles/minecraft/{quote(username)}',
            timeout=10,
        )
        if r.status_code == 404:
            return jsonify({'success': False, 'error': '未找到该玩家（可能名称有误或从未登录）'})
        if r.status_code != 200:
            return jsonify({'success': False, 'error': f'Mojang UUID 接口返回 {r.status_code}'})
        data = r.json()
        raw_uuid = data['id']
        name = data['name']
    except Exception as e:
        return jsonify({'success': False, 'error': f'UUID 查询失败: {str(e)}'})

    # 格式化 UUID（带连字符）
    formatted_uuid = (
        f"{raw_uuid[:8]}-{raw_uuid[8:12]}-{raw_uuid[12:16]}-"
        f"{raw_uuid[16:20]}-{raw_uuid[20:]}"
        if len(raw_uuid) == 32 else raw_uuid
    )

    # 2. UUID -> 皮肤 / 披风资料
    try:
        r = requests.get(
            f'https://sessionserver.mojang.com/session/minecraft/profile/{raw_uuid}',
            timeout=10,
        )
        if r.status_code != 200:
            return jsonify({'success': False, 'error': '获取皮肤资料失败'})
        profile = r.json()
    except Exception as e:
        return jsonify({'success': False, 'error': f'Profile 查询失败: {str(e)}'})

    skin_url = cape_url = None
    model = 'classic'

    for prop in profile.get('properties', []):
        if prop.get('name') == 'textures':
            try:
                decoded = base64.b64decode(prop['value']).decode('utf-8')
                textures = json.loads(decoded).get('textures', {})

                skin_info = textures.get('SKIN', {})
                skin_url = skin_info.get('url')
                if skin_info.get('metadata', {}).get('model') == 'slim':
                    model = 'slim'

                cape_url = textures.get('CAPE', {}).get('url')
            except Exception:
                pass
            break

    # 3. 下载纹理为 Base64，前端直接用作 img.src
    return jsonify({
        'success': True,
        'name': name,
        'uuid': raw_uuid,
        'uuid_formatted': formatted_uuid,
        'model': model,                     # classic / slim
        'skin_url': skin_url,
        'cape_url': cape_url,
        'skin_base64': fetch_image_as_base64(skin_url),
        'cape_base64': fetch_image_as_base64(cape_url),
    })


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)