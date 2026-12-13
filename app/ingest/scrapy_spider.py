"""命令行采集入口，复用网页采集的来源配置、重试、快照及审核队列。"""
import argparse
import time

from .. import config, database as db
from . import runner, store


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_id", type=int, nargs="?")
    parser.add_argument("--list", action="store_true", help="列出采集来源及编号")
    parser.add_argument("--pages", type=int, choices=range(1, 31), metavar="1–30",
                        help="官方栏目采集页数")
    parser.add_argument("--accounting", action="store_true", help="采集会计司三个政策栏目")
    parser.add_argument("--all-pages", action="store_true", help="采集会计司栏目官网公布的全部分页")
    args = parser.parse_args()
    db.init_db()
    store.seed_sources()
    sources = store.list_sources()
    if args.list:
        for source in sources:
            print(source["id"], source["adapter"], source["name"])
        return 0

    if args.accounting:
        if args.source_id is not None or (args.all_pages and args.pages is not None):
            parser.error("--accounting 不接受来源编号，--pages 与 --all-pages 互斥")
        jobs = [runner.submit(source["id"], pages=0 if args.all_pages else args.pages)
                for source in sources
                if source["enabled"] and source["list_url"] in config.ACCOUNTING_POLICY_LISTS]
        if not jobs:
            parser.error("会计司栏目均已停用")
        return wait_for_jobs(jobs)

    source = next((item for item in sources if item["id"] == args.source_id), None)
    if source is None:
        parser.error("请指定有效的来源编号，使用 --list 可查看")
    if args.pages is not None and source["adapter"] != "policy_list":
        parser.error("--pages 仅适用于官方栏目来源")
    if args.all_pages and (source["list_url"] not in config.ACCOUNTING_POLICY_LISTS or args.pages is not None):
        parser.error("--all-pages 仅适用于会计司栏目，且与 --pages 互斥")
    try:
        job_id = runner.submit(source["id"], pages=0 if args.all_pages else args.pages)
    except ValueError as exc:
        parser.error(str(exc))

    return wait_for_jobs([job_id])


def wait_for_jobs(job_ids):
    pending = set(job_ids)
    exit_code = 0
    try:
        while pending:
            for job_id in tuple(pending):
                job = db.get_conn().execute(
                    "SELECT * FROM ingest_jobs WHERE id=?", (job_id,)).fetchone()
                if job["status"] in ("pending", "running"):
                    continue
                print(f"任务 {job_id} {job['status']}，新增 {job['success']}，失败 {job['failed']}", flush=True)
                if job["fail_reason"]:
                    print(job["fail_reason"], flush=True)
                pending.remove(job_id)
                if job["status"] != "done":
                    exit_code = 1
            if pending:
                time.sleep(0.5)
    except KeyboardInterrupt:
        for job_id in pending:
            runner.stop(job_id)
        return 130
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
