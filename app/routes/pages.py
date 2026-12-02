"""HTML pages: home, search, browse and item detail."""

import gettext
from typing import Annotated, Literal
from urllib.parse import quote, urlencode, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import Field
from sqlalchemy import Connection

from app import facet_service, repository
from app.cache import CacheUnavailable
from app.config import get_settings
from app.db import get_conn
from app.deps import get_localized_catalog, require_type
from app.facets import FACETS, parse_values
from app.item_titles import ItemTexts, build_item_texts
from app.item_types import ItemType
from app.locale import LANGUAGE_COOKIE, available_languages
from app.repository import Catalog, Page, title_sort_key
from app.templating import templates

router = APIRouter()

MAX_FACET_VALUE_LENGTH = 500
ItemId = Annotated[int, Path(ge=0, le=2**63 - 1)]
PageNo = Annotated[int, Query(ge=1, le=100000)]
LocationFilter = Annotated[str, Query(max_length=500)]
FacetValue = Annotated[str, Field(max_length=MAX_FACET_VALUE_LENGTH)]
SortDirection = Literal["asc", "desc"]
HOME_RECENT = 6


def _facet_filters(**requested: list[str] | None) -> dict[str, list[str]]:
    filters = {}
    for key in FACETS:
        values = requested.get(key)
        seen: set[str] = set()
        selected = []
        for value in values or []:
            value = value.strip()
            if value and value.casefold() not in seen:
                selected.append(value)
                seen.add(value.casefold())
        if selected:
            filters[key] = selected
    return filters


def _facet_query(filters: dict[str, list[str]]) -> list[tuple[str, str]]:
    return [(key, value) for key, values in filters.items() for value in values]


def _query_url(path: str, params: list[tuple[str, str]]) -> str:
    return f"{path}?{urlencode(params)}" if params else path


def _facet_clear_urls(
    path: str, filters: dict[str, list[str]], preserved_params: list[tuple[str, str]]
) -> dict[str, str]:
    return {
        key: _query_url(
            path,
            preserved_params
            + _facet_query({other: values for other, values in filters.items() if other != key}),
        )
        for key in filters
    }


def _facet_value_clear_urls(
    path: str, filters: dict[str, list[str]], preserved_params: list[tuple[str, str]]
) -> dict[str, dict[str, str]]:
    urls: dict[str, dict[str, str]] = {}
    for key, values in filters.items():
        urls[key] = {}
        for value in values:
            remaining_filters = {
                other: [
                    selected for selected in selected_values if other != key or selected != value
                ]
                for other, selected_values in filters.items()
            }
            urls[key][value] = _query_url(
                path,
                preserved_params
                + _facet_query(
                    {other: selected for other, selected in remaining_filters.items() if selected}
                ),
            )
    return urls


def _local_redirect_target(target: str, root_path: str) -> str:
    parsed = urlsplit(target)
    if (
        not target.startswith("/")
        or target.startswith("//")
        or "\\" in target
        or parsed.scheme
        or parsed.netloc
    ):
        return f"{root_path}/"
    if root_path and target != root_path and not target.startswith(f"{root_path}/"):
        return f"{root_path}/"
    return target


def _item_texts(request: Request, spec, item: repository.Item) -> ItemTexts:
    translations = getattr(request.state, "translations", gettext.NullTranslations())
    language = getattr(request.state, "lang", get_settings().default_lang)
    return build_item_texts(spec, item.title, item.title_values, translations.gettext, language)


def _series_links(spec: ItemType, texts: ItemTexts) -> list[dict[str, str | None]]:
    """Build safely encoded links for the structured book-series subtitle."""
    return [
        {
            "title": part.title,
            "url": repository.series_title_url(spec, part.title),
            "volume": part.volume,
        }
        for part in texts.series_titles
    ]


def _item_facet_links(
    request: Request, conn: Connection, catalog: Catalog, spec: ItemType, tabs: list[repository.Tab]
) -> dict[tuple[str, str], list[tuple[str, str | None]]]:
    fields = {
        (facet_key, section.fields[index][1])
        for tab in tabs
        for section in tab.sections or []
        for index, facet_key in section.facet_fields.items()
    }
    canonical = {}
    for facet_key in {key for key, _ in fields}:
        try:
            terms = facet_service.terms(conn, catalog, request.app.state.cache, facet_key)
        except CacheUnavailable as exc:
            raise HTTPException(status_code=503, detail="Facet terms are unavailable") from exc
        canonical[facet_key] = {term.casefold(): term for term in terms}

    link_path = "/search" if get_settings().facet_link_target == "search" else f"/browse/{spec.key}"
    links = {}
    for facet_key, value in fields:
        links[(facet_key, value)] = []
        for term in parse_values(value):
            # A fresh item value may not yet be present in the cached term set.
            target = canonical[facet_key].get(term.casefold(), term)
            url = (
                _query_url(link_path, [(facet_key, target)])
                if len(target) <= MAX_FACET_VALUE_LENGTH
                else None
            )
            links[(facet_key, value)].append((term, url))
    return links


@router.get("/language")
def select_language(
    request: Request,
    lang: Annotated[str, Query(max_length=32)],
    next_path: Annotated[str, Query(alias="next", max_length=2048)] = "/",
) -> RedirectResponse:
    if lang not in {option.code for option in available_languages()}:
        raise HTTPException(status_code=400, detail="Unsupported language")
    root_path = request.scope.get("root_path", "")
    response = RedirectResponse(_local_redirect_target(next_path, root_path), status_code=303)
    response.set_cookie(
        LANGUAGE_COOKIE,
        lang,
        max_age=31536000,
        path=root_path or "/",
        secure=request.url.scheme == "https",
        httponly=True,
        samesite="lax",
    )
    return response


@router.get("/", response_class=HTMLResponse)
def home(
    request: Request,
    conn: Connection = Depends(get_conn),
    catalog: Catalog = Depends(get_localized_catalog),
):
    sections = [
        (spec, repository.recent(conn, spec, HOME_RECENT)) for spec in catalog.types.values()
    ]
    return templates.TemplateResponse(
        request,
        "index.html",
        {"types": catalog.types.values(), "sections": [s for s in sections if s[1]]},
    )


@router.get("/location/{name:path}", response_class=HTMLResponse)
def location(
    request: Request,
    name: Annotated[str, Path(max_length=500)],
    conn: Connection = Depends(get_conn),
    catalog: Catalog = Depends(get_localized_catalog),
):
    unknown = name == repository.UNKNOWN_LOCATION
    specs = (
        repository.types_without_location(conn, catalog)
        if unknown
        else repository.location_types(conn, catalog, name)
    )
    if not specs and not unknown:
        return RedirectResponse(f"{request.scope.get('root_path', '')}/")
    sections = [(spec, repository.recent(conn, spec, HOME_RECENT, name)) for spec in specs]
    return templates.TemplateResponse(
        request,
        "location.html",
        {
            "types": catalog.types.values(),
            "location": name,
            "unknown": unknown,
            "sections": [s for s in sections if s[1]],
        },
    )


@router.get("/terms/{facet_key}", response_class=HTMLResponse)
@router.get("/terms/{facet_key}/{type_key}", response_class=HTMLResponse)
def terms_index(
    request: Request,
    facet_key: str,
    type_key: str | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    page: PageNo = 1,
    conn: Connection = Depends(get_conn),
    catalog: Catalog = Depends(get_localized_catalog),
):
    try:
        names = facet_service.terms(conn, catalog, request.app.state.cache, facet_key, type_key)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Term index not found") from exc
    except CacheUnavailable as exc:
        raise HTTPException(status_code=503, detail="Facet terms are unavailable") from exc

    filtered = [name for name in names if q is None or q.casefold() in name.casefold()]
    settings = get_settings()
    sort_key = title_sort_key(settings.title_sort) if settings.title_sort else str.casefold
    filtered.sort(key=lambda name: (sort_key(name), name))

    page_size = settings.page_size
    pages = max(1, -(-len(filtered) // page_size))
    current_page = min(page, pages)
    start = (current_page - 1) * page_size
    terms = [
        {
            "name": name,
            "url": (
                _query_url(
                    f"/browse/{type_key}" if type_key else "/search",
                    [(facet_key, name)],
                )
                if len(name) <= MAX_FACET_VALUE_LENGTH
                else None
            ),
        }
        for name in filtered[start : start + page_size]
    ]
    result = Page(terms, len(filtered), current_page, page_size)
    path = f"/terms/{facet_key}" + (f"/{type_key}" if type_key else "")
    pager_params = [("q", q)] if q is not None else []
    pager = f"{path}?{urlencode(pager_params)}"
    return templates.TemplateResponse(
        request,
        "terms.html",
        {
            "types": catalog.types.values(),
            "facet_key": facet_key,
            "spec": catalog.types.get(type_key) if type_key else None,
            "q": q or "",
            "result": result,
            "pager": pager,
        },
    )


@router.get("/search", response_class=HTMLResponse)
def search(
    request: Request,
    q: Annotated[str | None, Query(max_length=200)] = None,
    type: Annotated[str, Query(max_length=40)] = "",
    location: LocationFilter = "",
    category: Annotated[list[FacetValue] | None, Query()] = None,
    genre: Annotated[list[FacetValue] | None, Query()] = None,
    author: Annotated[list[FacetValue] | None, Query()] = None,
    artist: Annotated[list[FacetValue] | None, Query()] = None,
    director: Annotated[list[FacetValue] | None, Query()] = None,
    actor: Annotated[list[FacetValue] | None, Query()] = None,
    publisher: Annotated[list[FacetValue] | None, Query()] = None,
    developer: Annotated[list[FacetValue] | None, Query()] = None,
    client: Annotated[list[FacetValue] | None, Query()] = None,
    studio: Annotated[list[FacetValue] | None, Query()] = None,
    recording_label: Annotated[list[FacetValue] | None, Query()] = None,
    page: PageNo = 1,
    conn: Connection = Depends(get_conn),
    catalog: Catalog = Depends(get_localized_catalog),
):
    selected = [type] if type in catalog.types else []
    settings = get_settings()
    filters = _facet_filters(
        category=category,
        genre=genre,
        author=author,
        artist=artist,
        director=director,
        actor=actor,
        publisher=publisher,
        developer=developer,
        client=client,
        studio=studio,
        recording_label=recording_label,
    )
    params = (
        ([("q", q)] if q is not None else [])
        + ([("type", type)] if type else [])
        + ([("location", location)] if location else [])
    )
    facet_clear_urls = _facet_clear_urls("/search", filters, params)
    facet_value_clear_urls = _facet_value_clear_urls("/search", filters, params)
    result = None
    pager = None
    if q is not None or filters:
        result = repository.search(
            conn,
            catalog,
            q or "",
            selected,
            page,
            settings.page_size,
            settings.title_sort,
            location or None,
            facet_filters=filters,
        )
        pager = "/search?" + urlencode(params + _facet_query(filters))
    return templates.TemplateResponse(
        request,
        "search.html",
        {
            "types": catalog.types.values(),
            "q": q or "",
            "selected_type": type,
            "location": location,
            "facet_filters": filters,
            "facet_clear_urls": facet_clear_urls,
            "facet_value_clear_urls": facet_value_clear_urls,
            "locations": repository.location_options(conn, catalog),
            "result": result,
            "pager": pager,
            "type_labels": {k: v.label for k, v in catalog.types.items()},
        },
    )


@router.get("/browse/{type_key}", response_class=HTMLResponse)
def browse(
    request: Request,
    type_key: str,
    location: LocationFilter = "",
    category: Annotated[list[FacetValue] | None, Query()] = None,
    genre: Annotated[list[FacetValue] | None, Query()] = None,
    author: Annotated[list[FacetValue] | None, Query()] = None,
    artist: Annotated[list[FacetValue] | None, Query()] = None,
    director: Annotated[list[FacetValue] | None, Query()] = None,
    actor: Annotated[list[FacetValue] | None, Query()] = None,
    publisher: Annotated[list[FacetValue] | None, Query()] = None,
    developer: Annotated[list[FacetValue] | None, Query()] = None,
    client: Annotated[list[FacetValue] | None, Query()] = None,
    studio: Annotated[list[FacetValue] | None, Query()] = None,
    recording_label: Annotated[list[FacetValue] | None, Query()] = None,
    sort: Annotated[SortDirection, Query()] = "asc",
    page: PageNo = 1,
    conn: Connection = Depends(get_conn),
    catalog: Catalog = Depends(get_localized_catalog),
):
    spec = require_type(type_key, catalog)
    settings = get_settings()
    filters = _facet_filters(
        category=category,
        genre=genre,
        author=author,
        artist=artist,
        director=director,
        actor=actor,
        publisher=publisher,
        developer=developer,
        client=client,
        studio=studio,
        recording_label=recording_label,
    )
    if any(FACETS[key].column(spec) is None for key in filters):
        raise HTTPException(status_code=400, detail="Facet not supported for item type")
    result = repository.search(
        conn,
        catalog,
        "",
        [spec.key],
        page,
        settings.page_size,
        settings.title_sort,
        location or None,
        issue_direction=sort if spec.issue else None,
        facet_filters=filters,
    )
    pager_params = [("sort", sort)] if spec.issue else []
    if location:
        pager_params.append(("location", location))
    pager_params.extend(_facet_query(filters))
    browse_path = f"/browse/{spec.key}"
    clear_preserved_params = ([("sort", sort)] if spec.issue else []) + (
        [("location", location)] if location else []
    )
    facet_clear_urls = _facet_clear_urls(
        browse_path,
        filters,
        clear_preserved_params,
    )
    facet_value_clear_urls = _facet_value_clear_urls(browse_path, filters, clear_preserved_params)
    location_clear_url = _query_url(
        browse_path,
        ([("sort", sort)] if spec.issue else []) + _facet_query(filters),
    )
    return templates.TemplateResponse(
        request,
        "browse.html",
        {
            "types": catalog.types.values(),
            "spec": spec,
            "location": location,
            "facet_filters": filters,
            "facet_clear_urls": facet_clear_urls,
            "facet_value_clear_urls": facet_value_clear_urls,
            "location_clear_url": location_clear_url,
            "sort_direction": sort,
            "result": result,
            "pager": f"/browse/{spec.key}?" + urlencode(pager_params),
            "type_labels": {k: v.label for k, v in catalog.types.items()},
        },
    )


@router.get("/browse/{type_key}/by-series", response_class=HTMLResponse)
def browse_series(
    request: Request,
    type_key: str,
    page: PageNo = 1,
    conn: Connection = Depends(get_conn),
    catalog: Catalog = Depends(get_localized_catalog),
):
    spec = require_type(type_key, catalog)
    settings = get_settings()
    if spec.key in {"journal", "magazine"} and spec.identifier and spec.issue:
        result = repository.browse_periodical_series(
            conn, spec, page, settings.page_size, settings.title_sort
        )
    elif spec.key == "book" and spec.series:
        result = repository.browse_book_series(
            conn, spec, page, settings.page_size, settings.title_sort
        )
    else:
        raise HTTPException(status_code=404, detail="Item not found")
    return templates.TemplateResponse(
        request,
        "browse.html",
        {
            "types": catalog.types.values(),
            "spec": spec,
            "result": result,
            "facet_filters": {},
            "series_view": True,
            "pager": f"/browse/{spec.key}/by-series?",
        },
    )


@router.get("/series/{type_key}", response_class=HTMLResponse)
def series_by_key(
    request: Request,
    type_key: str,
    kind: Literal["id", "title"],
    value: str,
    sort: Annotated[SortDirection, Query()] = "asc",
    page: PageNo = 1,
    conn: Connection = Depends(get_conn),
    catalog: Catalog = Depends(get_localized_catalog),
):
    spec = require_type(type_key, catalog)
    if spec.key not in {"journal", "magazine"} and not (
        spec.key == "book" and kind == "title"
    ):
        raise HTTPException(status_code=404, detail="Item not found")
    settings = get_settings()
    if kind == "title":
        result = repository.get_series_by_title(
            conn, catalog, spec, value, page, settings.page_size, sort, settings.title_sort
        )
    else:
        result = repository.get_series(
            conn, catalog, spec, value, page, settings.page_size, sort, settings.title_sort
        )
    if result is None or isinstance(result, list):
        raise HTTPException(status_code=404, detail="Item not found")
    action = f"/series/{spec.key}"
    params = {"kind": kind, "value": value}
    return templates.TemplateResponse(
        request,
        "series.html",
        {
            "types": catalog.types.values(),
            "series": result,
            "spec": spec,
            "sort_direction": sort,
            "series_action": action,
            "series_key": params,
            "pager": action + "?" + urlencode({**params, "sort": sort}),
        },
    )


@router.get("/series/{type_key}/by-title/{title:path}", response_class=HTMLResponse)
def series_by_title(
    request: Request,
    type_key: str,
    title: str,
    sort: Annotated[SortDirection, Query()] = "asc",
    page: PageNo = 1,
    conn: Connection = Depends(get_conn),
    catalog: Catalog = Depends(get_localized_catalog),
):
    spec = require_type(type_key, catalog)
    settings = get_settings()
    result = repository.get_series_by_title(
        conn, catalog, spec, title, page, settings.page_size, sort, settings.title_sort
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Item not found")

    if isinstance(result, list):
        if len(result) == 1:
            target = (
                f"{request.scope.get('root_path', '')}/series/{spec.key}/"
                f"{quote(result[0], safe='')}"
            )
            params = {
                key: request.query_params[key]
                for key in ("sort", "page", "lang")
                if key in request.query_params
            }
            if params:
                target += "?" + urlencode(params)
            return RedirectResponse(target)
        return templates.TemplateResponse(
            request,
            "series_choices.html",
            {
                "types": catalog.types.values(),
                "title": title,
                "options": [
                    (identifier, f"/series/{spec.key}/{quote(identifier, safe='')}")
                    for identifier in result
                ],
            },
        )

    action = repository.series_title_url(spec, title)
    return templates.TemplateResponse(
        request,
        "series.html",
        {
            "types": catalog.types.values(),
            "series": result,
            "spec": spec,
            "sort_direction": sort,
            "series_action": action,
            "pager": action + "?" + urlencode({"sort": sort}),
        },
    )


@router.get("/series/{type_key}/{series_id:path}", response_class=HTMLResponse)
def series(
    request: Request,
    type_key: str,
    series_id: str,
    sort: Annotated[SortDirection, Query()] = "asc",
    page: PageNo = 1,
    conn: Connection = Depends(get_conn),
    catalog: Catalog = Depends(get_localized_catalog),
):
    spec = require_type(type_key, catalog)
    if spec.key not in {"journal", "magazine"}:
        raise HTTPException(status_code=404, detail="Item not found")
    settings = get_settings()
    series = repository.get_series(
        conn, catalog, spec, series_id, page, settings.page_size, sort, settings.title_sort
    )
    if series is None:
        raise HTTPException(status_code=404, detail="Item not found")
    action = f"/series/{spec.key}/{quote(series.id, safe='')}"
    return templates.TemplateResponse(
        request,
        "series.html",
        {
            "types": catalog.types.values(),
            "series": series,
            "spec": spec,
            "sort_direction": sort,
            "series_action": action,
            "pager": action + "?" + urlencode({"sort": sort}),
        },
    )


@router.get("/item/{type_key}/{item_id}", response_class=HTMLResponse)
def item_detail(
    request: Request,
    type_key: str,
    item_id: ItemId,
    conn: Connection = Depends(get_conn),
    catalog: Catalog = Depends(get_localized_catalog),
):
    spec = require_type(type_key, catalog)
    item = repository.get_item(conn, catalog, spec, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Item not found")
    texts = _item_texts(request, spec, item)
    return templates.TemplateResponse(
        request,
        "item.html",
        {
            "types": catalog.types.values(),
            "item": item,
            "spec": spec,
            "texts": texts,
            "series_links": _series_links(spec, texts),
            "facet_links": _item_facet_links(request, conn, catalog, spec, item.tabs),
        },
    )


@router.get("/item/{type_key}/{item_id}/{tab_key}", response_class=HTMLResponse)
def item_tab(
    request: Request,
    type_key: str,
    item_id: ItemId,
    tab_key: str,
    conn: Connection = Depends(get_conn),
    catalog: Catalog = Depends(get_localized_catalog),
):
    """One tab: a fragment for the tab script, the whole item page for everyone else."""
    spec = require_type(type_key, catalog)
    if not any(t.key == tab_key for t in spec.tabs):
        raise HTTPException(status_code=404, detail="Unknown tab")
    if request.headers.get("x-requested-with") == "fetch":
        tab = repository.get_tab(conn, catalog, spec, item_id, tab_key)
        if tab is None:
            raise HTTPException(status_code=404, detail="Item not found")
        response = templates.TemplateResponse(
            request,
            "item/fragment.html",
            {
                "spec": spec,
                "tab": tab,
                "facet_links": _item_facet_links(request, conn, catalog, spec, [tab]),
            },
        )
    else:
        item = repository.get_item(conn, catalog, spec, item_id, load=tab_key)
        if item is None:
            raise HTTPException(status_code=404, detail="Item not found")
        texts = _item_texts(request, spec, item)
        response = templates.TemplateResponse(
            request,
            "item.html",
            {
                "types": catalog.types.values(),
                "item": item,
                "spec": spec,
                "texts": texts,
                "series_links": _series_links(spec, texts),
                "facet_links": _item_facet_links(request, conn, catalog, spec, item.tabs),
            },
        )
    response.headers["Vary"] = "X-Requested-With"
    return response
