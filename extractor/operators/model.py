import os
from glob import glob
import shutil
from PIL import Image
import fitz
from torch.nn import functional
from torch import no_grad, argmax
from transformers import ViTForImageClassification, ViTImageProcessor
from extractor.utils.logger import logger
import io
import pandas as pd
class VitGlyphClassifier:
    def __init__(self, model_dir:str="./resources/",model_cfg:dict={},mapping_dir:str=""):
        self.uncode_mapping = pd.read_csv(mapping_dir)
        self.model_cfg = model_cfg
        self.processor = ViTImageProcessor.from_pretrained(model_dir)
        self.model = ViTForImageClassification.from_pretrained(
            model_dir,
            num_labels=len(self.model_cfg['id2label']),
            id2label=self.model_cfg['id2label'],
            label2id=self.model_cfg['label2id']
        )
        
    
    def _vit_inference(self, image_object):
        try:
            input_tensor = self.processor(images=image_object,return_tensors="pt")
            with no_grad():
                logits = self.model(**input_tensor).logits
                probabilities = functional.softmax(logits, dim=-1)
            predicted_class = argmax(probabilities).item()
            class_name = self.model_cfg['id2label'][str(predicted_class)]
            char_value = self.uncode_mapping[self.uncode_mapping['char_name'] == class_name]['char_value'].values[0]
            return {
                "class_id": predicted_class,
                "class_name": class_name,
                "char_value":char_value
            },True,""
        except Exception as fail:
            return {
                "class_id": 0,
                "class_name": "UNK",
                "char_value":"?"
            },False,str(fail)

    
    def resolve(self,image_bytes):
        try:
            # image = Image.open(image_bytes)
            result,success,msg = self._vit_inference(image_object=image_bytes)
            return result,success,msg
        except Exception as e:
            return {'predicted_class': 0, 'predicted_class_name':""},False,str(e)

