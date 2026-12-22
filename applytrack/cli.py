"""`python -m applytrack ...`"""

import argparse
import sys
from pathlib import Path

from . import __version__
from .db import connect, default_db_path, init_db
from .models import delete_demo_users


def cmd_init_db(args):
    path = Path(args.db or default_db_path())
    init_db(path)
    print(f"applytrack: database ready at {path.resolve()}")
    return 0


def cmd_serve(args):
    from .app import create_app

    path = args.db or default_db_path()
    init_db(path)
    app = create_app(path)
    print(f"applytrack: http://127.0.0.1:{args.port}  (database: {Path(path).resolve()})")
    app.run(host=args.host, port=args.port, debug=args.debug)
    return 0


def cmd_cleanup_demo(args):
    path = args.db or default_db_path()
    init_db(path)
    conn = connect(path)
    try:
        removed = delete_demo_users(conn, args.days)
    finally:
        conn.close()
    print(f"applytrack: removed {removed} demo account(s) older than {args.days} day(s)")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(prog="applytrack", description="A job-application tracker.")
    parser.add_argument("--version", action="version", version=f"applytrack {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    init_parser = sub.add_parser("init-db", help="create the SQLite file and its tables")
    init_parser.add_argument("--db")
    init_parser.set_defaults(func=cmd_init_db)

    serve = sub.add_parser("serve", help="run the development server")
    serve.add_argument("--db")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=5000)
    serve.add_argument("--debug", action="store_true")
    serve.set_defaults(func=cmd_serve)

    cleanup = sub.add_parser("cleanup-demo", help="delete demo sandboxes nobody came back to")
    cleanup.add_argument("--db")
    cleanup.add_argument("--days", type=int, default=7)
    cleanup.set_defaults(func=cmd_cleanup_demo)

    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
