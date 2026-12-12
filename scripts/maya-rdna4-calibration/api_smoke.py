import base64
import json
import subprocess
import time
import urllib.error
import urllib.request

MARKER = 'MAYA_OK_1211'


def key_for(kind):
    ns, name, field = ('vllm', 'strata-api', 'API_KEY') if kind == 'strata' else ('litellm', 'masterkey', 'PROXY_MASTER_KEY')
    secret = json.loads(subprocess.check_output(['/usr/bin/kubectl', '-n', ns, 'get', 'secret', name, '-o', 'json']))
    return base64.b64decode(secret['data'][field]).decode().strip()


def call(base, path, key, body=None):
    if body is not None and body.get('stream'):
        raise ValueError('The JSON request helper requires stream=False')
    headers = {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json', 'Cache-Control': 'no-cache'}
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None, headers=headers)
    start = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=180) as response:
            data = json.load(response)
            return {'http': response.status, 'elapsed_s': time.monotonic() - start, 'response': data}
    except urllib.error.HTTPError as error:
        message = error.read().decode(errors='replace').replace(key, '<redacted>')
        raise RuntimeError(f'HTTP {error.code} from {path}: {message[:1500]}') from None


def suite(base, model, key, tools=True):
    result = {}
    settings = {'model': model, 'temperature': 0, 'max_tokens': 128,
                'chat_template_kwargs': {'enable_thinking': False}, 'stream': False}
    result['models'] = call(base, '/v1/models', key)
    assert model in [m['id'] for m in result['models']['response']['data']], 'Expected model is absent'
    result['greeting'] = call(base, '/v1/chat/completions', key, {
        **settings, 'messages': [{'role': 'user', 'content': 'Rispondi soltanto con ' + MARKER}]})
    assert MARKER in (result['greeting']['response']['choices'][0]['message'].get('content') or '')
    if not tools:
        return result
    functions = [{'type': 'function', 'function': {
        'name': 'echo_marker', 'description': 'Return the marker provided as the argument.',
        'parameters': {'type': 'object', 'properties': {'marker': {'type': 'string'}}, 'required': ['marker']}}}]
    messages = [{'role': 'user', 'content': 'Call echo_marker with marker ' + MARKER +
                 '. After the tool responds, return its result verbatim.'}]
    result['tool_call'] = call(base, '/v1/chat/completions', key, {
        **settings, 'messages': messages, 'tools': functions,
        'tool_choice': {'type': 'function', 'function': {'name': 'echo_marker'}}})
    message = result['tool_call']['response']['choices'][0]['message']
    calls = message.get('tool_calls') or []
    assert len(calls) == 1, 'Expected one parsed OpenAI tool call'
    tool = calls[0]
    assert tool['function']['name'] == 'echo_marker'
    assert json.loads(tool['function']['arguments']) == {'marker': MARKER}
    assistant = {'role': 'assistant', 'content': message.get('content'), 'tool_calls': calls}
    result['tool_result'] = call(base, '/v1/chat/completions', key, {
        **settings, 'messages': messages + [assistant, {'role': 'tool', 'tool_call_id': tool['id'],
                                                      'content': 'TOOL_RESULT_OK_1211'}],
        'tools': functions, 'tool_choice': 'none'})
    answer = result['tool_result']['response']['choices'][0]['message']
    assert 'TOOL_RESULT_OK_1211' in (answer.get('content') or '') and not answer.get('tool_calls')
    return result
