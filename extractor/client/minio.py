from minio import Minio
import uvicorn
from extractor.server import logger
import os
from pathlib import Path
from extractor.utils.conf_loader import Storage
from pathlib import Path
import json
# download and save model files from minio
def get_model(connection_info:Storage=None):
    base_path:str="./resources"
    model_version = os.getenv("MODEL_VERSION","v2")
    model_arch = os.getenv("MODEL_ARCH","vit")
    renewal = os.getenv("FORCE_RENEW","false")
    model_dir = f"glyph_classifier_{model_arch}/{model_version}"
    file_path = os.path.join(f"{base_path}/{model_dir}",'config.json')
    if os.path.exists(file_path):
        with open(file_path) as conf:
            model_cfg = json.load(conf)
            return f"{base_path}/{model_dir}",model_cfg
    os.makedirs(f"{base_path}/{model_dir}",exist_ok=True)
    model_cfg = {}
    client = Minio(
        endpoint=connection_info.address,
        access_key=connection_info.access_key.get_secret_value(),
        secret_key=connection_info.secret.get_secret_value(),
        secure=connection_info.secure
    )
    bucket = connection_info.model_bucket
    model = connection_info.model_path
    for item in client.list_objects(bucket,model,recursive=True):
        file_name = Path(item.object_name).name
        logger.info(f"Downloading {file_name}")
        file_path = os.path.join(f"{base_path}/{model_dir}",file_name)
        if os.path.exists(file_path):
            if bool(eval(renewal.capitalize())):
                logger.info(f"force renewal activated (downloading...)")
                client.fget_object(bucket,item.object_name,file_path)
                continue
            logger.info(f"file {file_path} already downloaded (skipping....)")
        else:
            logger.info(f"downloading model section to {file_path}")
            client.fget_object(bucket,item.object_name,file_path)
    client.fget_object("superpdf","glyph_resolver/glyph_unicode_mappings.csv",base_path+"/glyph_unicode_mappings.csv")
    expected_config = f"{base_path}/{model_dir}/config.json"
    if os.path.exists(expected_config):
        with open(expected_config) as conf:
            model_cfg = json.load(conf)
    return f"{base_path}/{model_dir}",model_cfg