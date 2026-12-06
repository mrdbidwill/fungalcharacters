"""Open read-only API (docs/DECISIONS.md: "open read-only API"). JSON, no sign-in, CC0 data.

    GET /api/v1/characters/?q=&part=&fungus_type=&general=&updated_since=YYYY-MM-DD&page=
    GET /api/v1/characters/<FCC code>
    GET /api/v1/value-options/<FCV code>
    GET /api/v1/releases/

Hidden items never appear. Fair-use limit per visitor (API_LIMIT_PER_MINUTE); over it: 429 with Retry-After.
"""
import datetime
import hashlib

from django.conf import settings
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import JsonResponse

from .models import (
    CHARACTER_TYPE, VALUE_TYPE, Character, CharacterFungusType, FungusType, Label, Release, ValueOption,
)

API_LIMIT_PER_MINUTE = 120
PAGE_SIZE = 100
META = {"license": "CC0 1.0", "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
        "cite": "Fungal Characters, https://fungalcharacters.org/", "docs": "https://fungalcharacters.org/api/"}


def _json(data, status=200, **headers):
    resp = JsonResponse(data, status=status, json_dumps_params={"ensure_ascii": False})
    resp["Access-Control-Allow-Origin"] = "*"          # public data: any website may read it
    resp["Cache-Control"] = "public, max-age=300"
    for k, v in headers.items():
        resp[k.replace("_", "-")] = v
    return resp


def _limited(request):
    from allauth.core.internal.httpkit import get_client_ip
    key = "api:" + hashlib.sha256((settings.SECRET_KEY + str(get_client_ip(request))).encode()).hexdigest()[:32]
    cache.add(key, 0, timeout=60)
    try:
        return cache.incr(key) > API_LIMIT_PER_MINUTE
    except ValueError:
        cache.set(key, 1, timeout=60)
        return False


def api_view(func):
    def wrapper(request, *args, **kwargs):
        if request.method not in ("GET", "HEAD"):   # HEAD too: some fetch tools ask it first (2026-12-05)
            return _json({"error": "Read-only API: use GET."}, status=405, Allow="GET, HEAD")
        if _limited(request):
            return _json({"error": f"Fair-use limit: {API_LIMIT_PER_MINUTE} requests a minute. Please slow down, "
                                   "or download a release instead."}, status=429, Retry_After="60")
        return func(request, *args, **kwargs)
    wrapper.__name__ = func.__name__
    return wrapper


def _visible(model):
    from .views import hidden_ids
    qs = model.objects.exclude(pk__in=hidden_ids(model))
    if model is ValueOption:
        qs = qs.exclude(character_id__in=hidden_ids(Character))
    return qs


def _labels(item_type, ids):
    out = {}
    for l in Label.objects.filter(labelable_type=item_type, labelable_id__in=list(ids)).order_by("language", "label_type"):
        out.setdefault(l.labelable_id, []).append({"language": l.language, "type": l.label_type, "text": l.text})
    return out


def _versions(item_type, ids):
    """Every community version of each item's definition, when it has more than one (2026-12-06)."""
    from .definitions import release_versions
    return {item_id: found for (_, item_id), found in release_versions(item_type, ids).items() if len(found) > 1}


def _value(v, labels, versions=None):
    d = {"code": v.code, "url": f"https://fungalcharacters.org/id/{v.code}", "name": v.name,
         "definition": v.description or None, "labels": labels.get(v.pk, []),
         "source": v.source.title if v.source_id and v.source else None}
    if versions and v.pk in versions:
        d["definitions"] = versions[v.pk]
    return d


def _character(c, labels, applies, values=None, value_labels=None, versions=None, value_versions=None):
    p = c.props
    d = {"code": c.code, "url": f"https://fungalcharacters.org/id/{c.code}", "name": c.name,
         "scientific_name": p.get("name_scientific"), "definition": c.description or None, "unit": p.get("unit"),
         "part": str(c.part) if c.part_id else None,
         "observation_method": str(c.observation_method) if c.observation_method_id else None,
         "value_type": c.display_option.name if c.display_option_id else None,          # permanent key
         "value_type_label": c.display_option.display_name("en") if c.display_option_id else None,
         "applies_to_fungus_types": applies.get(c.pk, []), "source": c.source.title if c.source_id and c.source else None,
         "labels": labels.get(c.pk, []), "updated_at": c.updated_at.isoformat()}
    if versions and c.pk in versions:
        d["definitions"] = versions[c.pk]
    if values is not None:
        d["value_options"] = [_value(v, value_labels, value_versions) for v in values]
    return d


def _applies(ids):
    out = {}
    for t in CharacterFungusType.objects.filter(character_id__in=list(ids)).select_related("fungus_type"):
        out.setdefault(t.character_id, []).append(str(t.fungus_type))
    return out


@api_view
def characters(request):
    qs = _visible(Character).select_related("part", "observation_method", "display_option", "source").order_by("code")
    q = request.GET.get("q", "").strip()
    if q:
        in_labels = Label.objects.filter(labelable_type=CHARACTER_TYPE, text__icontains=q).values("labelable_id")
        qs = qs.filter(Q(name__icontains=q) | Q(description__icontains=q) | Q(code__iexact=q) | Q(pk__in=in_labels))
    if request.GET.get("part"):
        qs = qs.filter(part__name__iexact=request.GET["part"])
    general = request.GET.get("general", "true").lower() not in ("false", "0", "no")
    if request.GET.get("fungus_type"):
        # A character with no fungus type applies to all fungi (the site shows "All fungi"), so it belongs in every
        # fungus type's list; general=false leaves those out (2026-12-05).
        name = request.GET["fungus_type"].strip()
        if not FungusType.objects.filter(name__iexact=name).exists():
            return _json({"error": "No such fungus type.", "fungus_types": list(
                FungusType.objects.order_by("name").values_list("name", flat=True))}, status=400)
        tagged = Q(fungus_type_tags__fungus_type__name__iexact=name)
        qs = qs.filter(tagged | Q(fungus_type_tags__isnull=True) if general else tagged).distinct()
    if request.GET.get("updated_since"):
        try:
            since = datetime.date.fromisoformat(request.GET["updated_since"])
        except ValueError:
            return _json({"error": "updated_since must be a date like 2026-11-26."}, status=400)
        qs = qs.filter(updated_at__date__gte=since)
    paginator = Paginator(qs, PAGE_SIZE)
    try:
        page = paginator.page(int(request.GET.get("page", "1")))
    except Exception:
        return _json({"error": "No such page."}, status=404)
    items = list(page)
    ids = [c.pk for c in items]
    labels, applies = _labels(CHARACTER_TYPE, ids), _applies(ids)
    base = request.build_absolute_uri(request.path)
    params = request.GET.copy()

    def link(n):
        params["page"] = n
        return f"{base}?{params.urlencode()}"
    versions = _versions(CHARACTER_TYPE, [c.pk for c in items])
    return _json({**META, "count": paginator.count, "page": page.number, "pages": paginator.num_pages,
                  "next": link(page.next_page_number()) if page.has_next() else None,
                  "previous": link(page.previous_page_number()) if page.has_previous() else None,
                  "results": [_character(c, labels, applies, versions=versions) for c in items]})


@api_view
def character(request, code):
    c = _visible(Character).select_related("part", "observation_method", "display_option", "source").filter(code=code).first()
    if c is None:
        return _json({"error": "No such character (or it is hidden).", "code": code}, status=404)
    values = list(_visible(ValueOption).filter(character=c).select_related("source").order_by("id"))
    return _json({**META, **_character(c, _labels(CHARACTER_TYPE, [c.pk]), _applies([c.pk]), values,
                                       _labels(VALUE_TYPE, [v.pk for v in values]), _versions(CHARACTER_TYPE, [c.pk]),
                                       _versions(VALUE_TYPE, [v.pk for v in values]))})


@api_view
def value_option(request, code):
    v = _visible(ValueOption).select_related("character", "source").filter(code=code).first()
    if v is None:
        return _json({"error": "No such value option (or it is hidden).", "code": code}, status=404)
    return _json({**META, **_value(v, _labels(VALUE_TYPE, [v.pk]), _versions(VALUE_TYPE, [v.pk])),
                  "character": {"code": v.character.code, "name": v.character.name,
                                "url": f"https://fungalcharacters.org/id/{v.character.code}"}})


@api_view
def releases(request):
    return _json({**META, "results": [
        {"version": r.version, "released": r.released_at.isoformat(), "notes": r.notes,
         "downloads": request.build_absolute_uri("/downloads/")} for r in Release.objects.order_by("-released_at", "-id")]})


def not_found(request, rest):
    """Any other address under /api/: a JSON 404 (2026-12-05), or the address with its missing slash."""
    from django.http import HttpResponsePermanentRedirect
    from django.urls import Resolver404, resolve
    if not request.path.endswith("/"):
        try:
            if resolve(request.path + "/").func is not not_found:
                return HttpResponsePermanentRedirect(request.path + "/" + (
                    "?" + request.META["QUERY_STRING"] if request.META.get("QUERY_STRING") else ""))
        except Resolver404:
            pass
    return _json({"error": "Not found. See https://fungalcharacters.org/api/ for the addresses.",
                  "path": request.path}, status=404)


def _openapi_spec():
    """OpenAPI 3.1 description of the four addresses (2026-12-05), for builders who import it to make tools."""
    error = {"$ref": "#/components/schemas/Error"}
    errors = {code: {"description": text, "content": {"application/json": {"schema": error}}}
              for code, text in (("404", "Not found (or hidden)."),
                                 ("429", f"Fair-use limit: over {API_LIMIT_PER_MINUTE} requests a minute from one "
                                         "address. Wait the Retry-After seconds."))}
    errors["429"]["headers"] = {"Retry-After": {"schema": {"type": "integer"}, "description": "Seconds to wait."}}

    def ok(schema, text):
        return {"200": {"description": text, "content": {"application/json": {"schema": schema}}}, **errors}

    def code_param(name, pattern, example):
        return {"name": name, "in": "path", "required": True, "example": example,
                "description": "Permanent code, any case.", "schema": {"type": "string", "pattern": pattern}}

    def query(name, text, **schema):
        return {"name": name, "in": "query", "required": False, "description": text,
                "schema": {"type": "string", **schema}}

    nullable = {"type": ["string", "null"]}
    label = {"type": "object", "properties": {"language": {"type": "string"}, "type": {"type": "string"},
                                              "text": {"type": "string"}}}
    versions = {"type": "array", "description": "Every community version of the definition, main first; present "
                                                "only when there is more than one. 'definition' is the main one.",
                "items": {"type": "object", "properties": {
                    "text": {"type": "string"}, "by": nullable, "agree": {"type": "integer"}, "main": {"type": "boolean"},
                    "source": {"type": ["object", "null"], "properties": {"title": {"type": "string"}, "url": nullable}}}}}
    value = {"type": "object", "properties": {
        "code": {"type": "string"}, "url": {"type": "string", "format": "uri"}, "name": {"type": "string"},
        "definition": nullable, "definitions": versions, "labels": {"type": "array", "items": label},
        "source": nullable}}
    character = {"type": "object", "properties": {
        "code": {"type": "string"}, "url": {"type": "string", "format": "uri"}, "name": {"type": "string"},
        "scientific_name": nullable, "definition": nullable, "definitions": versions, "unit": nullable, "part": nullable,
        "observation_method": nullable, "value_type": nullable, "value_type_label": nullable,
        "applies_to_fungus_types": {"type": "array", "items": {"type": "string"},
                                    "description": "Empty: applies to all fungi."},
        "source": nullable, "labels": {"type": "array", "items": label},
        "updated_at": {"type": "string", "format": "date-time"},
        "value_options": {"type": "array", "items": {"$ref": "#/components/schemas/ValueOption"},
                          "description": "Only when one character is asked for."}}}
    meta = {"license": {"type": "string"}, "license_url": {"type": "string"}, "cite": {"type": "string"},
            "docs": {"type": "string"}}
    return {
        "openapi": "3.1.0",
        "info": {"title": "Fungal Characters API", "version": "1",
                 "description": "Read-only, no key. The characters (observable features) used to describe and identify "
                                "fungi, with permanent codes (FCC#####, FCV#####). Data CC0 1.0; please cite as "
                                "\"Fungal Characters, https://fungalcharacters.org/\". Fair use: "
                                f"{API_LIMIT_PER_MINUTE} requests a minute; complete copies at "
                                "https://fungalcharacters.org/downloads/.",
                 "license": {"name": "CC0 1.0 (data)", "identifier": "CC0-1.0"}},
        "externalDocs": {"url": "https://fungalcharacters.org/api/"},
        "servers": [{"url": "https://fungalcharacters.org"}],
        "paths": {
            "/api/v1/characters/": {"get": {
                "operationId": "listCharacters", "summary": f"All characters, {PAGE_SIZE} per page (follow next).",
                "parameters": [
                    query("q", "Search names in every language, definitions and codes."),
                    query("part", "Part of the fungus, e.g. Cap."),
                    query("fungus_type", "e.g. Boletes: the characters for that fungus type plus those for all "
                                         "fungi. An unknown name gives 400 with the list of names."),
                    query("general", "false: leave out the characters for all fungi (with fungus_type).",
                          enum=["true", "false"]),
                    query("updated_since", "Changed on or after this date.", format="date"),
                    {"name": "page", "in": "query", "required": False, "schema": {"type": "integer", "minimum": 1}}],
                "responses": {**ok({"type": "object", "properties": {
                    **meta, "count": {"type": "integer"}, "page": {"type": "integer"}, "pages": {"type": "integer"},
                    "next": nullable, "previous": nullable,
                    "results": {"type": "array", "items": {"$ref": "#/components/schemas/Character"}}}},
                    "One page of characters."),
                    "400": {"description": "A bad parameter.", "content": {"application/json": {"schema": error}}}}}},
            "/api/v1/characters/{code}": {"get": {
                "operationId": "getCharacter", "summary": "One character with its value options and translations.",
                "parameters": [code_param("code", "^[Ff][Cc][Cc][0-9]{5,}$", "FCC00019")],
                "responses": ok({"allOf": [{"$ref": "#/components/schemas/Character"},
                                           {"type": "object", "properties": meta}]}, "The character.")}},
            "/api/v1/value-options/{code}": {"get": {
                "operationId": "getValueOption", "summary": "One value option and the character it belongs to.",
                "parameters": [code_param("code", "^[Ff][Cc][Vv][0-9]{5,}$", "FCV00001")],
                "responses": ok({"allOf": [{"$ref": "#/components/schemas/ValueOption"}, {
                    "type": "object", "properties": {**meta, "character": {"type": "object", "properties": {
                        "code": {"type": "string"}, "name": {"type": "string"}, "url": {"type": "string"}}}}}]},
                    "The value option.")}},
            "/api/v1/releases/": {"get": {
                "operationId": "listReleases", "summary": "The dated releases.",
                "responses": ok({"type": "object", "properties": {**meta, "results": {"type": "array", "items": {
                    "type": "object", "properties": {"version": {"type": "string"},
                                                     "released": {"type": "string", "format": "date"},
                                                     "notes": nullable, "downloads": {"type": "string"}}}}}},
                    "The releases, newest first.")}},
        },
        "components": {"schemas": {
            "Character": character, "ValueOption": value,
            "Error": {"type": "object", "required": ["error"], "properties": {"error": {"type": "string"}}},
        }},
    }


def openapi(request):
    return _json(_openapi_spec())


def llms_txt(request):
    """/llms.txt: a short guide for AI tools (2026-12-05)."""
    from django.http import HttpResponse
    from .models import Release
    from .views import ai_files
    release = Release.objects.order_by("-released_at", "-id").first()
    files = ai_files(release)
    lines = ["# Fungal Characters", "",
             "> A free, publicly maintained list of the characters (observable features) used to describe and identify "
             "fungi: names, definitions, value types and value options, each with a permanent code (FCC#####, FCV#####).",
             "", "Data license: CC0 1.0 (https://creativecommons.org/publicdomain/zero/1.0/). Please cite as: "
             f"Fungal Characters, release {release.version if release else '<version>'}, https://fungalcharacters.org/",
             "", "## API",
             f"- [API guide](https://fungalcharacters.org/api/): read-only JSON, no key, {API_LIMIT_PER_MINUTE} requests a minute",
             "- [OpenAPI 3.1 description](https://fungalcharacters.org/api/openapi.json)",
             "- Example: https://fungalcharacters.org/api/v1/characters/FCC00019"]
    if files:
        base = f"https://fungalcharacters.org/downloads/{release.version}/"
        lines += ["", f"## Tool files for describing a fungus from photos (release {release.version})",
                  f"- [Claude tool definition (input_schema)]({base}{files['tool']}): use tool_choice auto and ask "
                  "for the tool by name; current Claude models refuse a forced tool_choice"]
        if files.get("openai"):
            lines.append(f"- [OpenAI function definition (parameters)]({base}{files['openai']})")
        lines += [f"- [JSON Schema of a full description]({base}{files['schema']})",
                  "- Gemini: pass the tool's input_schema as parametersJsonSchema."]
    lines += ["", "## Complete copies", "- [Downloads](https://fungalcharacters.org/downloads/): dated releases "
              "(Excel, CSV, JSON, SQL, SKOS, SDD)", ""]
    resp = HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")
    resp["Access-Control-Allow-Origin"] = "*"
    return resp
