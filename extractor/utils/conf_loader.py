import json
from pydantic import BaseModel,ConfigDict,computed_field,SecretStr
from typing import Dict,List,Literal
import yaml





class Storage(BaseModel):
    host: str = "127.0.0.1"
    port: int = 9000
    access_key: SecretStr = ""
    secret: SecretStr = ""
    secure: bool = False
    model_bucket: str = ""
    model_path: str = ""
    @computed_field
    @property
    def address(self) -> str:
        return f"{self.host}:{self.port}"

class Server(BaseModel):
    host: str = ''
    port: int = 0
    num_of_workers: int = 0
    api_version: str = ''
    log_level: str = ''

class ConnectionInfo(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)
    Storage: Storage
    Server:Server
    def __init__(self, config_file_path:str) -> None:
        self.load_config(config_file_path)

    def load_config(self,config_file_path:str):
        with open(config_file_path, 'r') as yaml_in:
            yaml_object = yaml.safe_load(yaml_in)
        super().__init__(**yaml_object)

