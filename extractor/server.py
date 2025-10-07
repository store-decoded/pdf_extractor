from extractor.utils.conf_loader import Server
import uvicorn
from extractor.utils.logger import logger


# run rest api server with defined router
def rest_server(metrics:Server):
    logger.info(f'Starting server port={metrics.port}')
    uvicorn.run(f"extractor.cli.{metrics.api_version}:app",host=metrics.host, port=metrics.port, workers=metrics.num_of_workers,log_level=metrics.log_level)
