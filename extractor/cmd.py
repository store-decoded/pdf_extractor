import argparse
from argparse import ArgumentParser
from extractor.utils.conf_loader import ConnectionInfo
from extractor.server import rest_server


# read commandline args to initiate server
def main():
    parser = ArgumentParser(
        prog="Extractor",
        description="Extractor Web Api app",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    subcommands = parser.add_subparsers(
        title='subcommands',
        description='valid subcommands',
        help='additional help',
        dest='subcommand',
    )
    run_parser = subcommands.add_parser(
        'run',
        help='Run the rest server',
    )
    run_parser.add_argument(
        '-c', '--config',
        help='Path to the config yaml file',
    )
    run_parser.add_argument(
        '-H', '--host',
        type=str,
        default="0.0.0.0",
        help='Host ip to serve on',
    )
    run_parser.add_argument(
        '-p', '--port',
        type=int,
        default=9091,
        help='Port to listen on',
    )
    run_parser.add_argument(
        '-w', '--num-workers',
        type=int,
        default=4,
        help='Number of workers',
    )
    run_parser.add_argument(
        '-v', '--version',
        type=str,
        default='v1',
        help='Api Version',
    )
    run_parser.add_argument(
        '-a', '--loglevel',
        type=str,
        default="info",
        help='Api logging level',
    )
    args = parser.parse_args()
    if args.subcommand == 'run':
        if args.config is not None:
            config = ConnectionInfo(config_file_path=args.config)
            print(f"read config file as {config}")
        else:
            config.Server.port = args.port
            config.Server.host = args.host
            config.Server.num_of_workers = args.num_workers
            config.Server.api_version = args.version
            config.Server.log_level = args.loglevel
        rest_server(config.Server)
    else:
        parser.print_help()
    return None