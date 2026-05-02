"""xs-abi CLI entrypoint."""
from __future__ import annotations

from pathlib import Path

import typer


def _load_env() -> None:
    """启动前加载 .env，让 LLM_API_KEY 等变量对子模块可见."""
    env_path = Path.cwd() / ".env"
    if not env_path.exists():
        return
    try:
        from dotenv import load_dotenv  # type: ignore
        load_dotenv(env_path, override=False)
    except ImportError:
        pass


_load_env()

app = typer.Typer(help="XS_ABI 银行消金智能问数系统 CLI")
schema_app = typer.Typer(help="语义层操作")
data_app = typer.Typer(help="数据操作")
app.add_typer(schema_app, name="schema")
app.add_typer(data_app, name="data")


@schema_app.command("lint")
def schema_lint(
    path: Path = typer.Option(
        Path("semantic/models"),
        help="语义层 YAML 目录或文件",
    ),
) -> None:
    """校验语义层完整性与同义词唯一性."""
    from xs_abi.semantic.loader import load_directory
    from xs_abi.semantic.lint import lint
    from xs_abi.data.views import load_registry

    layer = load_directory(path)
    registry_path = Path("semantic/views/_registry.yml")
    views_dir = Path("semantic/views")
    registry = load_registry(registry_path) if registry_path.exists() else None
    errors = lint(layer, registry=registry, views_dir=views_dir if registry is not None else None)
    if not errors:
        typer.secho(f"OK: {len(layer.domains)} 域，{len(layer.all_metric_names())} metric，无 lint 错误", fg=typer.colors.GREEN)
        raise typer.Exit(0)
    for e in errors:
        typer.secho(str(e), fg=typer.colors.RED)
    typer.secho(f"共 {len(errors)} 条 lint 错误", fg=typer.colors.RED)
    raise typer.Exit(1)


@data_app.command("manifest")
def data_manifest(
    db: Path = typer.Option(Path("duckdb/xs_abi.duckdb"), help="DuckDB 路径"),
    output: Path = typer.Option(Path("data/ground_truth/manifest.yml"), help="Manifest 输出路径"),
    seed: int = typer.Option(42, help="记录到 manifest 的 seed"),
) -> None:
    """从 DuckDB 提取已知指标值，生成 Ground Truth Manifest YAML."""
    from xs_abi.data.manifest import generate_manifest
    generate_manifest(db, output, seed)
    typer.secho(f"✓ Manifest 已生成: {output}", fg=typer.colors.GREEN)


@data_app.command("build")
def data_build(
    config: Path = typer.Option(Path("semantic/config/seed.yml"), help="seed.yml 路径"),
    output: Path = typer.Option(Path("duckdb/xs_abi.duckdb"), help="输出 DuckDB 文件"),
    seed: int | None = typer.Option(None, help="随机种子（覆盖 config.seed）"),
) -> None:
    """执行 8 步造数流程，生成完整 DuckDB 文件."""
    from xs_abi.data.build import build
    typer.echo(f"开始造数: config={config} output={output}")
    build(config, output, seed)
    typer.secho(f"✓ 完成: {output}", fg=typer.colors.GREEN)


@data_app.command("verify")
def data_verify(
    db: Path = typer.Option(Path("duckdb/xs_abi.duckdb"), help="DuckDB 路径"),
    manifest: Path = typer.Option(Path("data/ground_truth/manifest.yml"), help="Manifest 路径"),
) -> None:
    """用 Manifest 做回归验收: 重跑每个 metric 的 SQL，对比 expected ± tolerance."""
    from xs_abi.data.verify import run_verification
    r = run_verification(db, manifest)
    if r.failed == 0:
        typer.secho(f"✓ 全部通过: {r.passed}/{r.total}", fg=typer.colors.GREEN)
        raise typer.Exit(0)
    typer.secho(f"✗ 失败 {r.failed}/{r.total}", fg=typer.colors.RED)
    for f in r.failures:
        typer.echo(f"  - {f}")
    raise typer.Exit(1)


@app.command("web")
def web(
    host: str = typer.Option("127.0.0.1", help="监听地址"),
    port: int = typer.Option(8080, help="端口"),
    reload: bool = typer.Option(False, help="开发模式自动重载"),
) -> None:
    """启动 NiceGUI 前端服务."""
    typer.secho(f"启动 NiceGUI: http://{host}:{port}", fg=typer.colors.GREEN)
    from xs_abi.app.main import run
    run(host=host, port=port, reload=reload)


if __name__ == "__main__":
    app()
