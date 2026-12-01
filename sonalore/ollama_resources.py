"""Explicit local Ollama resource inspection; no model downloads or server startup."""
from .model_setup import api
from .hardware import available_ram_mb
from .privacy import local_model_name,local_model_digest,check_model_info


def running_models(request=api):
    data=request('/api/ps',timeout=5)
    models=data.get('models') if isinstance(data,dict) else None
    if not isinstance(models,list) or len(models)>256:
        raise ValueError('Ollama kaynak yanıtı geçersiz.')
    rows=[]
    for item in models:
        if not isinstance(item,dict):
            raise ValueError('Ollama model bilgisi geçersiz.')
        name=item.get('name') or item.get('model')
        digest=item.get('digest')
        if not isinstance(name,str) or not name or len(name)>200 or not name.isprintable():
            raise ValueError('Ollama model adı geçersiz.')
        if not isinstance(digest,str) or not digest:
            raise ValueError('Ollama model sürümü eksik.')
        size=item.get('size')
        vram=item.get('size_vram')
        if type(size) is not int or type(vram) is not int or not 0<=vram<=size:
            raise ValueError('Ollama bellek bilgisi geçersiz.')
        expires=item.get('expires_at')
        rows.append(dict(name=name,digest=digest,size=size,vram=vram,
                         expires=expires[:80] if isinstance(expires,str) else ''))
    return rows


def inspect_resources(request=api):
    return dict(models=running_models(request),available_ram=available_ram_mb())


def unload_model(name,digest,request=api):
    local_model_name(name)
    current=next((m for m in running_models(request) if m['name']==name),None)
    if current is None:
        return inspect_resources(request)
    if current['digest']!=digest or local_model_digest(request('/api/tags',timeout=5),name)!=digest:
        raise ValueError('Model sürümü değişti. Listeyi yenileyin.')
    check_model_info(request('/api/show',{'model':name},timeout=15))
    response=request('/api/generate',{'model':name,'stream':False,'keep_alive':0},timeout=30)
    if not isinstance(response,dict) or response.get('error') or response.get('done') is not True:
        raise ValueError('Ollama model bırakma isteğini doğrulamadı.')
    result=inspect_resources(request)
    if any(m['name']==name for m in result['models']):
        raise ValueError('Model hâlâ yüklü görünüyor; başka bir işlem kullanıyor olabilir.')
    return result
