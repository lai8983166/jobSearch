"""CLI entry — `collector` command (typer-based).

Commands:
  version                    Print version
  init-companies             Load companies.yaml into DB
  db upgrade | status        Run / inspect migrations
  run --company <name>       Run collection for one company (Phase 1 wiring)
  run --all --city 北京       Run for all enabled companies in a city
"""

from __future__ import annotations

import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated

import typer
import yaml
from sqlalchemy import inspect
from sqlmodel import Session, select

from collector.config import get_settings
from collector.db import make_engine
from collector.models import Company, JobPosting

app = typer.Typer(no_args_is_help=True, add_completion=False)

# --- patterns ---
CAMPUS_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (r"campus", r"校招", r"join\.qq\.com", r"edu\.360", r"graduate", r"student")
]


@app.command()
def version() -> None:
    """Print collector version."""
    from collector import __version__

    typer.echo(__version__)


@app.command("init-companies")
def init_companies(
    yaml_path: Annotated[
        Path,
        typer.Option("--yaml", help="Path to companies.yaml"),
    ] = Path("config/companies.yaml"),
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Don't write DB")] = False,
) -> None:
    """Load companies.yaml into the DB. Detect campus URLs and warn."""
    settings = get_settings()
    if not yaml_path.exists():
        typer.echo(f"ERROR: {yaml_path} not found", err=True)
        raise typer.Exit(1)

    data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        typer.echo("ERROR: companies.yaml must be a top-level list", err=True)
        raise typer.Exit(1)

    campus_warnings: list[str] = []
    enabled_count = 0
    skipped_count = 0
    inserted = 0

    engine = make_engine(settings.db_path) if not dry_run else None
    if engine is not None:
        from collector.db import init_db

        init_db(engine)

    session = Session(engine) if engine is not None else None
    try:
        for item in data:
            name = item.get("name")
            if not name:
                skipped_count += 1
                continue
            careers_url = item.get("careers_url")
            enabled = bool(item.get("enabled", False))

            if careers_url and any(p.search(careers_url) for p in CAMPUS_PATTERNS):
                campus_warnings.append(f"  {name}: {careers_url}")
                enabled = False  # safety: don't enable until user verifies

            if not enabled:
                skipped_count += 1
                continue

            enabled_count += 1

            if session is not None:
                existing = session.exec(select(Company).where(Company.name == name)).first()
                if existing:
                    existing.careers_url = careers_url
                    existing.adapter_type = item.get("adapter_type", "self_built")
                    existing.adapter_config = item.get("adapter_config", {})
                    existing.cities = item.get("cities", [])
                    existing.hq_city = item.get("hq_city")
                    existing.category = item.get("category")
                    session.add(existing)
                else:
                    session.add(Company(
                        name=name,
                        category=item.get("category"),
                        hq_city=item.get("hq_city"),
                        cities=item.get("cities", []),
                        careers_url=careers_url,
                        adapter_type=item.get("adapter_type", "self_built"),
                        adapter_config=item.get("adapter_config", {}),
                        enabled=True,
                    ))
                    inserted += 1
        if session is not None:
            session.commit()
    finally:
        if session is not None:
            session.close()
        if engine is not None:
            engine.dispose()

    typer.echo(f"Parsed {len(data)} companies from yaml")
    typer.echo(f"  enabled: {enabled_count}")
    typer.echo(f"  skipped (disabled or campus-URL): {skipped_count}")
    typer.echo(f"  inserted: {inserted}")
    if campus_warnings:
        typer.echo("\nWARN — campus-recruitment URL patterns detected (NOT enabled):")
        for w in campus_warnings:
            typer.echo(w)
        typer.echo("→ verify and switch to social-recruitment URL, then re-run.")


db_app = typer.Typer(help="Database operations")
app.add_typer(db_app, name="db")


@db_app.command("status")
def db_status() -> None:
    """Show DB path and table list."""
    settings = get_settings()
    if not settings.db_path.exists():
        typer.echo(f"DB not created yet: {settings.db_path}")
        typer.echo("Run `collector db upgrade` first.")
        return
    engine = make_engine(settings.db_path)
    insp = inspect(engine)
    tables = insp.get_table_names()
    typer.echo(f"DB: {settings.db_path}")
    typer.echo(f"Tables ({len(tables)}): {', '.join(sorted(tables))}")
    engine.dispose()


@db_app.command("upgrade")
def db_upgrade() -> None:
    """Run alembic migrations to head."""
    try:
        from alembic import command
        from alembic.config import Config

        settings = get_settings()
        settings.db_path.parent.mkdir(parents=True, exist_ok=True)
        alembic_ini = Path("alembic.ini")
        if not alembic_ini.exists():
            typer.echo("ERROR: alembic.ini not found (run from project root)", err=True)
            raise typer.Exit(1)
        cfg = Config(str(alembic_ini))
        cfg.set_main_option("sqlalchemy.url", settings.db_url)
        command.upgrade(cfg, "head")
        typer.echo("Migrations applied.")
    except ImportError as err:
        typer.echo("alembic not installed. Run: pip install alembic", err=True)
        raise typer.Exit(1) from err


@app.command()
def adapters() -> None:
    """List registered adapter types."""
    from collector.adapters.registry import default_registry

    registry = default_registry()
    typer.echo(f"Registered adapter types ({len(registry.known_types())}):")
    for t in registry.known_types():
        cls = registry._registry[t]  # noqa: SLF001
        status = getattr(cls, "_STATUS", "ready")
        typer.echo(f"  {t:20s} {cls.__name__:30s} [{status}]")


@app.command()
def probe_company(
    company: Annotated[str, typer.Option("--company", help="Company name to probe")],
    show_browser: Annotated[bool, typer.Option("--show-browser", help="Run headful for debugging")] = False,
) -> None:
    """Probe a single company and persist the result."""
    from collector.models import ProbeResult
    from collector.probe import probe_company as _probe

    settings = get_settings()
    engine = make_engine(settings.db_path)
    with Session(engine) as s:
        c = s.exec(select(Company).where(Company.name == company)).first()
        if not c:
            typer.echo(f"Company not found: {company}", err=True)
            raise typer.Exit(1)
        if not c.careers_url:
            typer.echo(f"No careers_url set for {company}. Set it first:", err=True)
            typer.echo(f"  update companies.yaml: {company}.careers_url = 'https://...'")
            typer.echo("  then: collector init-companies")
            raise typer.Exit(1)
        typer.echo(f"Probing {company} ({c.careers_url})...")
        result = _probe(c, headless=not show_browser)

    with Session(engine) as s:
        # Always persist a new row (history).
        result_row = ProbeResult(**result.model_dump(exclude={"id"}))
        s.add(result_row)
        s.commit()
        s.refresh(result_row)

    _print_probe_result(company, result)
    engine.dispose()


@app.command()
def probes(
    company: Annotated[str | None, typer.Option("--company", help="Filter by company")] = None,
    only_latest: Annotated[bool, typer.Option("--latest", help="Only latest probe per company")] = True,
    only_skip: Annotated[bool, typer.Option("--skip", help="Only probes recommending skip")] = False,
) -> None:
    """List probe results."""
    from collector.models import ProbeResult

    settings = get_settings()
    engine = make_engine(settings.db_path)
    with Session(engine) as s:
        stmt = select(ProbeResult, Company).join(Company, ProbeResult.company_id == Company.id)
        if company:
            stmt = stmt.where(Company.name == company)
        if only_skip:
            stmt = stmt.where(ProbeResult.recommendation == "skip")
        stmt = stmt.order_by(ProbeResult.probed_at.desc())
        rows = s.exec(stmt).all()

    if only_latest and not company:
        # Dedupe by company, keep latest
        seen: set[int] = set()
        deduped = []
        for r, c in rows:
            if c.id in seen:
                continue
            seen.add(c.id)
            deduped.append((r, c))
        rows = deduped

    typer.echo(f"Probe results ({len(rows)}):")
    typer.echo(f"  {'company':18s} {'ats':15s} {'api':4s} {'v':>2s} {'c':>2s} {'rec':7s} {'reason':30s}")
    typer.echo(f"  {'-'*18} {'-'*15} {'-'*4} {'-'*2} {'-'*2} {'-'*7} {'-'*30}")
    for r, c in rows:
        reason = (r.skip_reason or "")[:30]
        typer.echo(
            f"  {c.name[:18]:18s} {(r.ats_detected or '?'):15s} "
            f"{'Y' if r.api_accessible else 'N':4s} "
            f"{r.value_score:>2d} {r.cost_score:>2d} {r.recommendation:7s} {reason:30s}"
        )
    engine.dispose()


@app.command()
def probe_pending(
    limit: Annotated[int, typer.Option("--limit", help="Max companies to probe (each ~20s)")] = 10,
    skip_already_probed: Annotated[bool, typer.Option("--skip-probed", help="Skip companies with prior probe")] = True,
) -> None:
    """Probe companies that have careers_url but no adapter_config yet."""
    from collector.models import ProbeResult
    from collector.probe import probe_company as _probe

    settings = get_settings()
    engine = make_engine(settings.db_path)
    with Session(engine) as s:
        # Find candidates: enabled + has careers_url + empty adapter_config
        all_cos = s.exec(
            select(Company).where(Company.enabled).where(Company.careers_url.is_not(None))  # type: ignore[attr-defined]
        ).all()
        candidates = [c for c in all_cos if not c.adapter_config]

        if skip_already_probed:
            probed_ids = set(s.exec(select(ProbeResult.company_id)).all())
            candidates = [c for c in candidates if c.id not in probed_ids]

        candidates = candidates[:limit]
        if not candidates:
            typer.echo("No pending companies to probe.")
            return
        typer.echo(f"Probing {len(candidates)} companies (limit={limit})...")

        for i, c in enumerate(candidates, 1):
            typer.echo(f"\n[{i}/{len(candidates)}] {c.name} ({c.careers_url})")
            try:
                result = _probe(c, headless=True)
                with Session(engine) as s2:
                    s2.add(ProbeResult(**result.model_dump(exclude={"id"})))
                    s2.commit()
                tag = result.recommendation.upper()
                typer.echo(f"  → {tag}  v={result.value_score} c={result.cost_score} ats={result.ats_detected}")
                if result.skip_reason:
                    typer.echo(f"    reason: {result.skip_reason}")
            except Exception as e:
                typer.echo(f"  ERROR: {type(e).__name__}: {e}")

    engine.dispose()


def _print_probe_result(company: str, result) -> None:
    typer.echo("")
    typer.echo(f"Result for {company}:")
    typer.echo(f"  ATS detected:      {result.ats_detected}")
    typer.echo(f"  API accessible:    {result.api_accessible}")
    typer.echo(f"  Job count (page):  {result.job_count_estimate}")
    typer.echo(f"  SDE keyword hits:  {result.sde_keyword_hits if hasattr(result, 'sde_keyword_hits') else '?'}")
    typer.echo(f"  Beijing SDE est:   {result.beijing_sde_estimate}")
    typer.echo(f"  Value score:       {result.value_score}/5")
    typer.echo(f"  Cost score:        {result.cost_score}/5")
    typer.echo(f"  Recommendation:    {result.recommendation.upper()}")
    if result.skip_reason:
        typer.echo(f"  Skip reason:       {result.skip_reason}")
    if result.notes:
        typer.echo(f"  Notes:             {result.notes}")


@app.command()
def stats() -> None:
    """Show overall stats: counts, distributions, recent trends."""
    from collector.stats import format_text, gather

    settings = get_settings()
    engine = make_engine(settings.db_path)
    with Session(engine) as s:
        snapshot = gather(s)
    typer.echo(format_text(snapshot))
    engine.dispose()


@app.command()
def diff(
    company: Annotated[str, typer.Option("--company", help="Company name")],
    since: Annotated[str, typer.Option("--since", help="Window: 7d / 1w / 1m / YYYY-MM-DD")] = "7d",
    limit: Annotated[int, typer.Option("--limit", help="Max new/removed rows each")] = 30,
) -> None:
    """Show added/removed postings for a company within a time window."""
    from collector.query import parse_since

    settings = get_settings()
    engine = make_engine(settings.db_path)
    try:
        cutoff = parse_since(since)
    except ValueError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e
    if cutoff is None:
        cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=7)

    with Session(engine) as s:
        target = s.exec(select(Company).where(Company.name == company)).first()
        if not target:
            typer.echo(f"Company not found: {company}", err=True)
            raise typer.Exit(1)

        added = s.exec(
            select(JobPosting)
            .where(JobPosting.company_id == target.id)
            .where(JobPosting.first_seen_at >= cutoff)
            .order_by(JobPosting.first_seen_at.desc())
            .limit(limit)
        ).all()
        removed = s.exec(
            select(JobPosting)
            .where(JobPosting.company_id == target.id)
            .where(JobPosting.removed_at.is_not(None))  # type: ignore[attr-defined]
            .where(JobPosting.removed_at >= cutoff)
            .order_by(JobPosting.removed_at.desc())
            .limit(limit)
        ).all()

    typer.echo(f"Diff for {company} (since {since}):")
    typer.echo(f"  Added: {len(added)}")
    for j in added:
        pub = j.published_at.isoformat() if j.published_at else "?"
        typer.echo(f"    [{j.job_id_on_site}] {j.title}  | {j.location} | pub={pub}")
    typer.echo(f"  Removed: {len(removed)}")
    for j in removed:
        rem = j.removed_at.isoformat()[:19] if j.removed_at else "?"
        typer.echo(f"    [{j.job_id_on_site}] {j.title}  | removed_at={rem}")

    engine.dispose()


@app.command()
def query(
    company: Annotated[str | None, typer.Option("--company", help="Exact company name")] = None,
    search: Annotated[str | None, typer.Option("--search", help="Substring in title/department")] = None,
    city: Annotated[str | None, typer.Option("--city", help="Substring in location")] = None,
    category: Annotated[
        str | None,
        typer.Option("--category", help="backend/frontend/algorithm/mobile/qa/devops/..."),
    ] = None,
    since: Annotated[
        str | None,
        typer.Option("--since", help="7d / 1w / 1m / YYYY-MM-DD"),
    ] = None,
    include_removed: Annotated[
        bool, typer.Option("--include-removed", help="Show removed postings too")
    ] = False,
    include_internship: Annotated[
        bool, typer.Option("--include-internship", help="Include 实习 postings")
    ] = False,
    include_campus: Annotated[
        bool, typer.Option("--include-campus", help="Include 校招 postings")
    ] = False,
    limit: Annotated[int, typer.Option("--limit", help="Max rows (0=unlimited)")] = 50,
    fmt: Annotated[str, typer.Option("--format", help="table|json|csv")] = "table",
    output: Annotated[
        Path | None, typer.Option("--output", help="Write to file instead of stdout")
    ] = None,
) -> None:
    """Query collected job postings."""
    from collector.query import (
        QueryFilter,
        fetch,
        parse_since,
        to_csv,
        to_json,
        to_table,
        write_output,
    )

    settings = get_settings()
    engine = make_engine(settings.db_path)
    try:
        cutoff = parse_since(since)
    except ValueError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e

    flt = QueryFilter(
        company=company,
        search=search,
        city=city,
        category=category,
        since=cutoff,
        include_removed=include_removed,
        include_internship=include_internship,
        include_campus=include_campus,
        limit=limit,
    )
    with Session(engine) as s:
        rows = fetch(s, flt)

    if fmt == "json":
        content = to_json(rows)
    elif fmt == "csv":
        content = to_csv(rows)
    elif fmt == "table":
        content = to_table(rows)
        if output is None:
            # Add a small summary line for interactive use
            content = f"{content}\n\n{len(rows)} row(s)"
    else:
        typer.echo(f"Unknown format: {fmt}. Use table|json|csv", err=True)
        raise typer.Exit(1)

    write_output(content, output)
    engine.dispose()


@app.command()
def export(
    output: Annotated[Path, typer.Option("--output", help="Output file (csv)")],
    company: Annotated[str | None, typer.Option("--company")] = None,
    city: Annotated[str | None, typer.Option("--city")] = None,
    include_removed: Annotated[bool, typer.Option("--include-removed")] = True,
) -> None:
    """Export all collected postings to CSV (full snapshot)."""
    from collector.query import QueryFilter, fetch, to_csv, write_output

    settings = get_settings()
    engine = make_engine(settings.db_path)
    flt = QueryFilter(
        company=company,
        city=city,
        include_removed=include_removed,
        limit=0,  # unlimited
    )
    with Session(engine) as s:
        rows = fetch(s, flt)
    write_output(to_csv(rows), output)
    typer.echo(f"Exported {len(rows)} row(s) → {output}")
    engine.dispose()


@app.command()
def health(
    limit: Annotated[int, typer.Option("--limit", help="Show top N companies by last_seen_at")] = 20,
    show_disabled: Annotated[bool, typer.Option("--show-disabled", help="Also list disabled companies")] = False,
) -> None:
    """Show per-company collection status and consecutive failures."""
    from sqlmodel import func
    from sqlmodel import select as sm_select

    from collector.models import CollectionRun, JobPosting

    settings = get_settings()
    engine = make_engine(settings.db_path)
    with Session(engine) as s:
        # Overall counts
        enabled_count = s.exec(
            select(Company).where(Company.enabled == True)  # noqa: E712
        ).all()
        total_jobs = s.exec(
            sm_select(func.count()).select_from(JobPosting).where(JobPosting.removed_at.is_(None))
        ).one()

        typer.echo("=" * 70)
        typer.echo("Collector Health")
        typer.echo("=" * 70)
        typer.echo(f"Companies: enabled={len(enabled_count)} / total={s.exec(sm_select(func.count()).select_from(Company)).one()}")
        typer.echo(f"Active job postings: {total_jobs}")

        # Per-company last run + consecutive failures
        rows: list[dict] = []
        all_companies = s.exec(sm_select(Company)).all()
        for c in all_companies:
            recent = s.exec(
                select(CollectionRun)
                .where(CollectionRun.company_id == c.id)
                .order_by(CollectionRun.id.desc())
                .limit(settings.consecutive_failure_threshold)
            ).all()
            consec = 0
            for r in recent:
                if r.status == "failed":
                    consec += 1
                else:
                    break
            last = recent[0] if recent else None
            rows.append({
                "company": c,
                "consec": consec,
                "last": last,
            })

        # Sort: enabled first, then last_run desc
        rows.sort(key=lambda r: (
            not r["company"].enabled,
            -(r["last"].id if r["last"] else 0),
        ))

        enabled_rows = [r for r in rows if r["company"].enabled]
        disabled_rows = [r for r in rows if not r["company"].enabled]

        typer.echo(f"\nTop {min(limit, len(enabled_rows))} enabled companies:")
        typer.echo(f"  {'status':6s} {'company':18s} {'adapter':18s} {'last_status':10s} {'added':>6s} {'cf':>3s}")
        typer.echo("  " + "-" * 66)
        for r in enabled_rows[:limit]:
            c = r["company"]
            last = r["last"]
            tag = "OK" if (last and last.status == "success") else ("FAIL" if last and last.status == "failed" else "NEW")
            added = last.jobs_added if last else 0
            last_status = (last.status if last else "—")[:10]
            typer.echo(
                f"  {tag:6s} {c.name[:18]:18s} {c.adapter_type[:18]:18s} "
                f"{last_status:10s} {added:>6d} {r['consec']:>3d}"
            )

        if show_disabled and disabled_rows:
            typer.echo(f"\nDisabled companies ({len(disabled_rows)}):")
            for r in disabled_rows[:20]:
                c = r["company"]
                typer.echo(f"  {c.name[:30]:30s} adapter={c.adapter_type} cf={r['consec']}")

    engine.dispose()


@app.command()
def enable(
    company: Annotated[str, typer.Option("--company", help="Company name to enable")],
) -> None:
    """Re-enable a previously auto-disabled company."""
    settings = get_settings()
    engine = make_engine(settings.db_path)
    with Session(engine) as s:
        c = s.exec(select(Company).where(Company.name == company)).first()
        if not c:
            typer.echo(f"Not found: {company}", err=True)
            raise typer.Exit(1)
        before = c.enabled
        c.enabled = True
        s.add(c)
        s.commit()
        typer.echo(f"{company}: enabled={before} → True")
    engine.dispose()


@app.command()
def disable(
    company: Annotated[str, typer.Option("--company", help="Company name to disable")],
) -> None:
    """Manually disable a company (skip in scheduling)."""
    settings = get_settings()
    engine = make_engine(settings.db_path)
    with Session(engine) as s:
        c = s.exec(select(Company).where(Company.name == company)).first()
        if not c:
            typer.echo(f"Not found: {company}", err=True)
            raise typer.Exit(1)
        before = c.enabled
        c.enabled = False
        s.add(c)
        s.commit()
        typer.echo(f"{company}: enabled={before} → False")
    engine.dispose()


@app.command()
def probe(
    adapter: Annotated[str, typer.Option("--adapter", help="Adapter type, e.g. moka")],
    config: Annotated[
        str,
        typer.Option("--config", help='JSON adapter_config, e.g. \'{"slug":"zhihu"}\''),
    ],
    city: Annotated[str, typer.Option("--city", help="City filter")] = "北京",
    limit: Annotated[int, typer.Option("--limit", help="Stop after N postings")] = 3,
) -> None:
    """Live-test an adapter against a real careers site (single fetch)."""
    import asyncio
    import json as json_mod

    from collector.adapters.registry import default_registry

    registry = default_registry()
    if not registry.is_registered(adapter):
        typer.echo(f"Unknown adapter: {adapter}. Available: {registry.known_types()}", err=True)
        raise typer.Exit(1)

    cfg = json_mod.loads(config)
    fake_company = type("FakeCompany", (), {
        "id": 0, "name": "<probe>", "adapter_type": adapter, "adapter_config": cfg,
    })()
    built = registry.build(fake_company)
    typer.echo(f"Probing {adapter} with config={cfg}, city={city}, limit={limit}")

    async def _go():
        count = 0
        async for raw in built.fetch_job_listings(location_filter=city):
            typer.echo(
                f"  [{raw.job_id_on_site}] {raw.title} | {raw.location} | "
                f"pub={raw.raw_published_at}"
            )
            count += 1
            if count >= limit:
                break
        return count

    try:
        n = asyncio.run(_go())
        typer.echo(f"Fetched {n} posting(s).")
    except NotImplementedError as e:
        typer.echo(f"Adapter is a stub: {e}", err=True)
        raise typer.Exit(2) from e
    except Exception as e:
        typer.echo(f"Probe failed: {type(e).__name__}: {e}", err=True)
        raise typer.Exit(1) from e


@app.command()
def run(
    company: Annotated[str | None, typer.Option("--company", help="Company name to run")] = None,
    all_companies: Annotated[bool, typer.Option("--all", help="Run all enabled companies")] = False,
    city: Annotated[str, typer.Option("--city", help="Filter companies by city")] = "北京",
    adapter_type: Annotated[
        str | None,
        typer.Option("--adapter-type", help="Only run companies of this adapter type"),
    ] = None,
    include_internship: Annotated[bool, typer.Option("--include-internship")] = False,
    include_campus: Annotated[bool, typer.Option("--include-campus")] = False,
    ignore_probe_skip: Annotated[
        bool,
        typer.Option("--ignore-probe-skip", help="Run even companies probed as 'skip'"),
    ] = False,
    only_probe_do: Annotated[
        bool,
        typer.Option("--only-probe-do", help="Only run companies probed as 'do'"),
    ] = False,
) -> None:
    """Run collection for one or all enabled companies."""
    from collector.adapters.registry import default_registry
    from collector.filters import SdeFilter
    from collector.models import ProbeResult
    from collector.runner import CollectionRunner

    settings = get_settings()
    engine = make_engine(settings.db_path)
    runner = CollectionRunner(
        engine=engine,
        registry=default_registry(),
        settings=settings,
        sde_filter=SdeFilter(
            include_internship=include_internship,
            include_campus=include_campus,
        ),
        city_filter=city,
    )

    with Session(engine) as session:
        # Build latest-probe map: company_id → recommendation
        latest_probe: dict[int, str] = {}
        for r in session.exec(select(ProbeResult).order_by(ProbeResult.probed_at.desc())).all():
            if r.company_id not in latest_probe:
                latest_probe[r.company_id] = r.recommendation

        if all_companies:
            from sqlalchemy import text as sa_text

            stmt = select(Company).where(Company.enabled == True)  # noqa: E712
            if city:
                stmt = stmt.where(
                    sa_text("exists (select 1 from json_each(company.cities) where value = :city)").bindparams(city=city)
                )
            if adapter_type:
                stmt = stmt.where(Company.adapter_type == adapter_type)
            companies = session.exec(stmt).all()

            # Apply probe filters
            before = len(companies)
            if only_probe_do:
                companies = [c for c in companies if latest_probe.get(c.id) == "do"]
            elif not ignore_probe_skip:
                skipped = [c for c in companies if latest_probe.get(c.id) == "skip"]
                companies = [c for c in companies if latest_probe.get(c.id) != "skip"]
                if skipped:
                    typer.echo(f"Skipping {len(skipped)} company(ies) probed as 'skip' (use --ignore-probe-skip to override):")
                    for c in skipped[:10]:
                        typer.echo(f"  {c.name}")
            typer.echo(f"After probe filter: {before} → {len(companies)}")
        elif company:
            companies = session.exec(select(Company).where(Company.name == company)).all()
            if not companies:
                typer.echo(f"Company not found: {company}", err=True)
                raise typer.Exit(1)
        else:
            typer.echo("Specify --company NAME or --all", err=True)
            raise typer.Exit(1)

    typer.echo(f"Running {len(companies)} company(s)...")
    results = [runner.run_company(c) for c in companies]
    engine.dispose()

    added = sum(r.jobs_added for r in results)
    updated = sum(r.jobs_updated for r in results)
    removed = sum(r.jobs_removed for r in results)
    failed = [r for r in results if r.status == "failed"]
    typer.echo(
        f"  added={added} updated={updated} removed={removed} "
        f"success={sum(1 for r in results if r.status == 'success')} "
        f"failed={len(failed)}"
    )
    for r in results:
        status_emoji = "OK" if r.status == "success" else "FAIL"
        typer.echo(f"  [{status_emoji}] {r.company_name}: +{r.jobs_added} ~{r.jobs_updated} -{r.jobs_removed}")


if __name__ == "__main__":
    sys.exit(app())
