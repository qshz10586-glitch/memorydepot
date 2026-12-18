"""命令行入口。"""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__, archive, catalog as catalog_mod, xapps
from .convert import ConversionError, UpgradeNotNeeded, convert, inspect


def _print_json(data) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _cmd_inspect(args) -> int:
    try:
        result = inspect(args.backup, catalog_mod.load(args.catalog))
    except (ConversionError, FileNotFoundError, archive.BackupError) as exc:
        print(f"检查失败：{exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001
        print(f"检查失败（未预期错误）：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    if args.json:
        _print_json(result)
    else:
        print(f"备份：{result['path']}")
        if result.get("source_app"):
            print(f"来源应用：{result['source_app']}")
            counts = result["counts"]
            print("数据：" + "，".join(f"{k} {v}" for k, v in counts.items()))
            targets = result["supported_targets"]
            print("可转换到：" + (", ".join(map(str, targets)) if targets else "无"))
            return 0
        print(f"数据库版本：{result['db_version']}")
        if result["app_versions"]:
            print("对应 App 版本：" + " / ".join(result["app_versions"]))
        print(f"identity：{result['identity_hash'] or '无'}")
        print(f"来源：{result['branch']}")
        print(f"完整性：{result['integrity']}")
        print(f"附件：{result['attachments']} 个")
        counts = result["counts"]
        if counts:
            print("数据：" + "，".join(f"{k} {v}" for k, v in counts.items()))
        targets = result["supported_targets"]
        print("可转换到：" + (", ".join(map(str, targets)) if targets else "无"))
        if result["branch"] != "upstream":
            print("提示：这不是标准 upstream 备份；fork 备份需加 --allow-fork 或勾选第三方。")
    return 0


def _cmd_convert(args) -> int:
    try:
        if args.profile in xapps.EXPORT_TARGETS:
            if args.dry_run:
                imported = xapps.load_any(args.backup)
                target_version = xapps.normalize_app_version(
                    args.profile, getattr(args, "app_version", None))
                conversations = len([c for c in imported.conversations if c.messages])
                if args.json:
                    _print_json({
                        "dry_run": True,
                        "target_app": args.profile,
                        "target_app_version": target_version,
                        "conversations": conversations,
                        "messages": imported.message_count,
                        "providers": len(imported.providers),
                        "warnings": imported.warnings,
                    })
                else:
                    print(f"将导出到 {args.profile} {target_version}："
                          f"{conversations} 个会话 / {imported.message_count} 条消息 / "
                          f"{len(imported.providers)} 个供应商")
                    for warning in imported.warnings:
                        print("提示：" + warning)
                    print("（dry-run，未写出文件）")
                return 0
            out, imported = xapps.export_to(
                args.backup, args.profile, args.output,
                app_version=getattr(args, "app_version", None))
            if args.json:
                _print_json({
                    "output": str(out),
                    "target_app": args.profile,
                    "target_app_version": xapps.normalize_app_version(
                        args.profile, getattr(args, "app_version", None)),
                    "conversations": len([c for c in imported.conversations if c.messages]),
                    "messages": imported.message_count,
                    "providers": len(imported.providers),
                    "notes": imported.notes,
                    "warnings": imported.warnings,
                })
            else:
                print("\n".join(imported.notes))
                for warning in imported.warnings:
                    print("提示：" + warning)
                print(f"已写出：{out}")
            return 0
        if not args.to:
            print("转换到 RikkaHub/agent 时必须指定 --to 目标版本", file=sys.stderr)
            return 2
        if args.profile == "agent":
            from .fork import convert_to_fork
            out, report = convert_to_fork(
                args.backup,
                args.to,
                args.output,
                allow_fork=args.allow_fork,
                reset_settings=args.reset_settings,
                keep_original=args.keep_original,
                vacuum=not args.no_vacuum,
                dry_run=args.dry_run,
                upstream_catalog=catalog_mod.load(args.catalog),
            )
        else:
            out, report = convert(
                args.backup,
                args.to,
                args.output,
                dry_run=args.dry_run,
                force=args.force,
                keep_original=args.keep_original,
                allow_fork=args.allow_fork,
                reset_settings=args.reset_settings,
                vacuum=not args.no_vacuum,
                catalog=catalog_mod.load(args.catalog),
            )
    except UpgradeNotNeeded as exc:
        print(f"{exc} 如需按目标格式重新规范化，可加 --force。", file=sys.stderr)
        return 3
    except (ConversionError, FileNotFoundError, archive.BackupError, ValueError) as exc:
        print(f"转换失败：{exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001 - 兜底，避免把 traceback 甩给普通用户
        print(f"转换失败（未预期错误）：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    if args.json:
        _print_json(report.as_dict())
    else:
        print(report.to_text())
        if args.dry_run:
            print("（dry-run，未写出文件）")
    return 0


def _cmd_serve(args) -> int:
    from .web import serve

    serve(port=args.port, open_browser=args.open, catalog_path=args.catalog)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="memorydepot",
        description="枫桥 MemoryDepot——AI 聊天备份互转（RikkaHub DB 8–35 双向，支持 DeepSeek/Chatbox/Cherry/Kelivo/Operit）",
    )
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_inspect = sub.add_parser("inspect", help="查看备份的版本与内容结构")
    p_inspect.add_argument("backup")
    p_inspect.add_argument("--json", action="store_true")
    p_inspect.add_argument("--catalog")
    p_inspect.set_defaults(func=_cmd_inspect)

    p_convert = sub.add_parser("convert", help="把备份转换成目标数据库版本")
    p_convert.add_argument("backup")
    p_convert.add_argument(
        "--to", type=int,
        help="目标数据库版本（--profile agent 时填 agent 的版本号，如 31）；"
             "导出到 deepseek/chatbox/cherry/kelivo/operit 时不需要",
    )
    p_convert.add_argument(
        "--profile", choices=["upstream", "agent", *xapps.EXPORT_TARGETS],
        default="upstream",
        help="目标应用：upstream=官方 RikkaHub（默认），agent=rikkahub-agent，"
             "deepseek=DeepSeek 历史备份 ZIP（格式 3），"
             "chatbox/kelivo=Chatbox V2 备份 ZIP（Kelivo 用「从 Chatbox 导入」），"
             "cherry=Cherry Studio 2.x 备份 ZIP，"
             "operit=Operit 数据库备份 ZIP",
    )
    p_convert.add_argument(
        "--app-version",
        help="目标应用版本（可选版本列表之一，列表只增不删）；不填用最新版。"
             "Chatbox/Kelivo/Cherry/Operit 的备份格式相同，版本会影响报告和 Cherry 元数据",
    )
    p_convert.add_argument("-o", "--output")
    p_convert.add_argument("--dry-run", action="store_true")
    p_convert.add_argument("--force", action="store_true", help="版本相同时仍重新规范化")
    p_convert.add_argument("--keep-original", action="store_true", help="把原备份作为 sidecar 放进输出包")
    p_convert.add_argument("--allow-fork", action="store_true", help="允许非 upstream 的 identity")
    p_convert.add_argument(
        "--reset-settings",
        action="store_true",
        help="清空 settings.json（目标 App 用默认设置），只迁移聊天记录/记忆/附件",
    )
    p_convert.add_argument(
        "--no-vacuum",
        action="store_true",
        help="跳过 VACUUM（更快，但输出体积偏大且旧数据可能残留在空闲页）",
    )
    p_convert.add_argument("--json", action="store_true")
    p_convert.add_argument("--catalog")
    p_convert.set_defaults(func=_cmd_convert)

    p_serve = sub.add_parser("serve", help="启动本地网页界面")
    p_serve.add_argument("--port", type=int, default=8765)
    p_serve.add_argument("--open", action="store_true", help="启动后打开浏览器")
    p_serve.add_argument("--catalog")
    p_serve.set_defaults(func=_cmd_serve)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)
