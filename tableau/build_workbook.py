# Writes fly_or_float.twbx. Use --check to validate against Tableau's XSD (needs lxml).
import sys
import tempfile
import uuid
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr as q

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from flyfloat import decision  # noqa: E402
from flyfloat.db import connect  # noqa: E402

XSD = "https://raw.githubusercontent.com/tableau/tableau-document-schemas/main/schemas/2026_1/twb_2026.1.0.xsd"
BLUE, ORANGE, GREY, INK, MUTED = "#257de0", "#f47230", "#b8b8b8", "#191919", "#666666"
A = decision.assumptions()

EXTRACTS = {
    "lanes": """SELECT product AS Product, origin AS "Made in", round(value_per_unit, 2) AS "Value per unit", round(kg_per_unit, 3) AS "Kg per unit",
                       round(value_per_kg, 2) AS "Value per kg", round(air_share, 4) AS "Share flown"
                FROM value_density ORDER BY ALL""",
    "sourcing": """SELECT month AS Month, product AS Product, origin AS "Made in", sum(value_usd)::BIGINT AS "Import value"
                   FROM clean_lanes WHERE product <> 'Keyboards' GROUP BY ALL ORDER BY ALL""",
    "china_keyboards": """SELECT month AS Month, round(tonnes)::BIGINT AS Tonnes, round(value_per_kg, 2) AS "Declared value per kg"
                          FROM china_keyboards ORDER BY month""",
}
TYPES = {"VARCHAR": ("string", "dimension", "nominal", "129"), "DATE": ("date", "dimension", "ordinal", "7"),
         "DOUBLE": ("real", "measure", "quantitative", "5"), "BIGINT": ("integer", "measure", "quantitative", "20")}
FORMATS = {"Value per unit": 'c"$"#,##0.00', "Value per kg": 'c"$"#,##0', "Declared value per kg": 'c"$"#,##0', "Share flown": "p0%", "Import value": 'c"$"#,##0,,"M"'}

PARAMS = {  # caption, default, min, max, step, format
    "Parameter 1": ("Air rate, $ per kg", A["air_rate"], 1, 15, 0.01, 'c"$"#,##0.00'),
    "Parameter 2": ("Chance of losing the sale", 0.15, 0, 0.6, 0.01, "p0%"),
}
other = decision.lateness_cost(0, A["gross_margin"], A["days_saved"], A["carrying_rate"])
CALCS = {
    "Calculation_1": ("Break-even risk", "real", "measure", "quantitative", "p0%",
                      f"MAX(0, (([Parameters].[Parameter 1] - {A['sea_rate']}) / AVG([Value per kg]) - {other:.6f}) * {(1 - A['gross_margin']) / A['gross_margin']:.6f})"),
    "Calculation_2": ("Decision", "string", "measure", "nominal", None,
                      'IF [Calculation_1] <= [Parameters].[Parameter 2] THEN "Fly" ELSE "Float" END'),
}


def ds_name(t: str) -> str:
    return f"federated.{t}"


def column(name, spec, caption=None, formula=None, fmt=None) -> str:
    dt, role, typ = spec[:3]
    attrs = f"{f'caption={q(caption)} ' if caption else ''}datatype='{dt}' {f'default-format={q(fmt)} ' if fmt else ''}name='[{name}]' role='{role}' type='{typ}'"
    return f"<column {attrs}><calculation class='tableau' formula={q(formula)} /></column>" if formula else f"<column {attrs} />"


def param_columns() -> str:
    return "".join(
        f"<column caption={q(c)} datatype='real' default-format={q(f)} name='[{n}]' param-domain-type='range' role='measure' type='quantitative' value='{v}'>"
        f"<calculation class='tableau' formula='{v}' /><range granularity='{s}' max='{hi}' min='{lo}' /></column>"
        for n, (c, v, lo, hi, s, f) in PARAMS.items())


def datasource(t: str, cols: list[tuple[str, str]]) -> str:
    rel = "".join(f"<column datatype='{TYPES[k][0]}' name={q(c)} ordinal='{i}' />" for i, (c, k) in enumerate(cols))
    meta = "".join(
        f"<metadata-record class='column'><remote-name>{c}</remote-name><remote-type>{TYPES[k][3]}</remote-type><local-name>[{c}]</local-name>"
        f"<parent-name>[{t}.csv]</parent-name><remote-alias>{c}</remote-alias><ordinal>{i}</ordinal><local-type>{TYPES[k][0]}</local-type>"
        f"<aggregation>{'Sum' if TYPES[k][1] == 'measure' else 'Year' if k == 'DATE' else 'Count'}</aggregation><contains-null>true</contains-null></metadata-record>"
        for i, (c, k) in enumerate(cols))
    body = "".join(column(c, TYPES[k], fmt=FORMATS.get(c)) for c, k in cols)
    if t == "lanes":
        body += "".join(column(n, (dt, role, typ), cap, f, fmt) for n, (cap, dt, role, typ, fmt, f) in CALCS.items())
    return (f"<datasource caption='{t}' inline='true' name='{ds_name(t)}' version='18.1'><connection class='federated'><named-connections>"
            f"<named-connection caption='{t}' name='textscan.{t}'><connection class='textscan' directory='Data' filename='{t}.csv' password='' server='' /></named-connection>"
            f"</named-connections><relation connection='textscan.{t}' name='{t}.csv' table='[{t}#csv]' type='table'>"
            f"<columns character-set='UTF-8' header='yes' locale='en_US' separator=','>{rel}</columns></relation><metadata-records>{meta}</metadata-records></connection>"
            f"<aliases enabled='yes' />{body}</datasource>")


DERIV = {"none": "None", "avg": "Avg", "sum": "Sum", "usr": "User", "tmn": "Month-Trunc"}


def inst(code: str) -> str:
    # code looks like 'avg:Value per kg:qk'
    d, col, key = code.split(":")
    return f"<column-instance column='[{col}]' derivation='{DERIV[d]}' name='[{code}]' pivot='key' type='{'quantitative' if key == 'qk' else 'nominal'}' />"


def worksheet(name, title, sub, t, cols, use, rows, columns, mark, enc="", filters="", sort="", style="", params=False, mark_style="") -> str:
    ref = lambda c: f"[{ds_name(t)}].[{c}]"
    kinds, names = dict(cols), {u.split(":")[1] for u in use}
    deps = "".join(column(c, TYPES[kinds[c]], fmt=FORMATS.get(c)) for c in kinds if c in names)
    if any(n.startswith("Calculation") for n in names):
        deps += "" if "Value per kg" in names else column("Value per kg", TYPES["DOUBLE"], fmt=FORMATS["Value per kg"])
        deps += "".join(column(n, (dt, role, typ), cap, f, fmt) for n, (cap, dt, role, typ, fmt, f) in CALCS.items())
    deps += "".join(inst(u) for u in use)
    run = f"<run bold='true' fontcolor='{INK}' fontsize='12'>{escape(title)}</run><run>Æ\n</run><run fontcolor='{MUTED}' fontsize='9'>{escape(sub)}</run>"
    pds = "<datasource caption='Parameters' name='Parameters' />" if params else ""
    pdep = f"<datasource-dependencies datasource='Parameters'>{param_columns()}</datasource-dependencies>" if params else ""
    return (f"<worksheet name={q(name)}><layout-options><title><formatted-text>{run}</formatted-text></title></layout-options><table><view>"
            f"<datasources>{pds}<datasource caption='{t}' name='{ds_name(t)}' /></datasources>{pdep}"
            f"<datasource-dependencies datasource='{ds_name(t)}'>{deps}</datasource-dependencies>{filters}{sort}<aggregation value='true' /></view>"
            f"<style>{style}</style><panes><pane selection-relaxation-option='selection-relaxation-allow'><view><breakdown value='auto' /></view>"
            f"<mark class='{mark}' />{f'<encodings>{enc}</encodings>' if enc else ''}{mark_style}</pane></panes>"
            f"<rows>{rows if rows.startswith('(') else ref(rows)}</rows><cols>{ref(columns)}</cols></table><simple-id uuid='{{{str(uuid.uuid5(uuid.NAMESPACE_URL, name)).upper()}}}' /></worksheet>")


def colour_map(field: str, colours: dict[str, str]) -> str:
    m = "".join(f"<map to='{c}'><bucket>&quot;{k}&quot;</bucket></map>" for k, c in colours.items())
    return f"<style-rule element='mark'><encoding attr='color' field='{field}' type='palette'>{m}</encoding></style-rule>"


def axis(field: str, title: str, extra: str = "") -> str:
    return f"<style-rule element='axis'><format attr='title' class='0' field='{field}' scope='{'cols' if 'x' in extra else 'rows'}' value={q(title)} /></style-rule>"


def labels(colour: str | None = None) -> str:
    c = f"<format attr='mark-color' value='{colour}' />" if colour else ""
    return f"<style><style-rule element='mark'>{c}</style-rule></style>" if c else ""


def build() -> None:
    con, schema = connect(), {}
    (HERE / "data").mkdir(exist_ok=True)
    for t, sql in EXTRACTS.items():
        con.execute(f"COPY ({sql}) TO '{(HERE / 'data' / f'{t}.csv').as_posix()}' (HEADER)")
        schema[t] = [(r[0], r[1]) for r in con.execute(f"DESCRIBE {sql}").fetchall()]
    L, S, K = (f"[{ds_name(t)}]" for t in EXTRACTS)

    sheets = [
        worksheet("Break-even", "How risky must the sea route be before flying pays?", "Break-even chance of a lost sale. Goods made in Vietnam.", "lanes", schema["lanes"],
                  ["none:Product:nk", "none:Made in:nk", "usr:Calculation_1:qk", "usr:Calculation_2:nk", "avg:Value per kg:qk", "avg:Value per unit:qk"],
                  "none:Product:nk", "usr:Calculation_1:qk", "Bar",
                  enc=f"<color column='{L}.[usr:Calculation_2:nk]' /><text column='{L}.[usr:Calculation_1:qk]' /><lod column='{L}.[avg:Value per kg:qk]' /><lod column='{L}.[avg:Value per unit:qk]' />",
                  filters=f"<filter class='categorical' column='{L}.[none:Made in:nk]'><groupfilter function='member' level='[none:Made in:nk]' member='&quot;Vietnam&quot;' /></filter>",
                  sort=f"<computed-sort column='{L}.[none:Product:nk]' direction='ASC' using='{L}.[usr:Calculation_1:qk]' /><slices><column>{L}.[none:Made in:nk]</column></slices>",
                  style=axis(f"{L}.[usr:Calculation_1:qk]", "Chance of losing the sale", "x") + colour_map(f"{L}.[usr:Calculation_2:nk]", {"Fly": BLUE, "Float": GREY}),
                  params=True, mark_style="<style><style-rule element='mark'><format attr='mark-labels-show' value='true' /><format attr='mark-labels-cull' value='true' /></style-rule></style>"),
        worksheet("Already sorted", "Importers already fly what is valuable per kilo", "Each dot is one product from one country, latest 12 months.", "lanes", schema["lanes"],
                  ["none:Product:nk", "none:Made in:nk", "avg:Value per kg:qk", "avg:Share flown:qk"], "avg:Share flown:qk", "avg:Value per kg:qk", "Circle",
                  enc=f"<lod column='{L}.[none:Product:nk]' /><lod column='{L}.[none:Made in:nk]' />",
                  style=axis(f"{L}.[avg:Value per kg:qk]", "Value per kg", "x") + axis(f"{L}.[avg:Share flown:qk]", "Share of weight flown"), mark_style=labels(BLUE)),
        worksheet("Where it comes from", "Vietnam has overtaken China", "Monthly US import value by country. Keyboards left out.", "sourcing", schema["sourcing"],
                  ["tmn:Month:qk", "none:Made in:nk", "sum:Import value:qk"], "sum:Import value:qk", "tmn:Month:qk", "Line",
                  enc=f"<color column='{S}.[none:Made in:nk]' />",
                  style=axis(f"{S}.[sum:Import value:qk]", "Import value") + axis(f"{S}.[tmn:Month:qk]", "", "x")
                  + colour_map(f"{S}.[none:Made in:nk]", {"China": ORANGE, "Vietnam": BLUE, "Thailand": "#8c8c8c", "Malaysia": "#adadad", "Taiwan": "#cccccc"})),
        worksheet("Chinese keyboards", "Why Chinese keyboards are left out", "Declared value per kg. Under $3 since November 2025, far below a real keyboard.", "china_keyboards", schema["china_keyboards"],
                  ["tmn:Month:qk", "avg:Declared value per kg:qk", "sum:Tonnes:qk"], "avg:Declared value per kg:qk", "tmn:Month:qk", "Line",
                  enc=f"<lod column='{K}.[sum:Tonnes:qk]' />", style=axis(f"{K}.[avg:Declared value per kg:qk]", "Value per kg") + axis(f"{K}.[tmn:Month:qk]", "", "x"), mark_style=labels(BLUE)),
    ]
    names = ["Break-even", "Already sorted", "Where it comes from", "Chinese keyboards"]

    # x, y, w, h out of 100000
    spots = [(800, 17500, 49000, 40500), (50200, 17500, 49000, 40500), (800, 58500, 49000, 37500), (50200, 58500, 49000, 37500)]
    zones = "".join(f"<zone h='{h}' id='{10 + i}' name={q(n)} w='{w}' x='{x}' y='{y}' />" for i, (n, (x, y, w, h)) in enumerate(zip(names, spots)))
    head = (f"<run bold='true' fontcolor='{INK}' fontsize='20'>Fly or float?</run><run>Æ\n</run>"
            f"<run fontcolor='{MUTED}' fontsize='11'>When air freight is worth paying for on PC peripherals. Move the sliders to test a rate or a risk.</run>")
    foot = f"<run fontcolor='{MUTED}' fontsize='8'>Source: US Census Bureau, U.S. Imports of Merchandise, 2022 to 2026. All importers. Assumes 45% gross margin, 25 days saved, 10% a year holding cost.</run>"
    zones += f"<zone h='10500' id='2' type-v2='text' w='61000' x='800' y='1500'><formatted-text>{head}</formatted-text></zone>"
    zones += "".join(f"<zone h='7500' id='{4 + i}' mode='slider' param='[Parameters].[{p}]' type-v2='paramctrl' w='18000' x='{62500 + i * 18500}' y='2500' />" for i, p in enumerate(PARAMS))
    zones += f"<zone h='5500' id='8' name='Break-even' pane-specification-id='0' param='{L}.[usr:Calculation_2:nk]' type-v2='color' w='18000' x='800' y='12000' />"
    zones += f"<zone h='3500' id='9' type-v2='text' w='98400' x='800' y='96200'><formatted-text>{foot}</formatted-text></zone>"
    dash = (f"<dashboard name='Fly or Float'><style /><size maxheight='900' maxwidth='1200' minheight='900' minwidth='1200' />"
            f"<zones><zone h='100000' id='1' type-v2='layout-basic' w='100000' x='0' y='0'>{zones}</zone></zones>"
            f"<simple-id uuid='{{{str(uuid.uuid5(uuid.NAMESPACE_URL, 'dash')).upper()}}}' /></dashboard>")
    views = "".join(f"<viewpoint name={q(n)}><zoom type='entire-view' /></viewpoint>" for n in names)
    windows = f"<window class='dashboard' maximized='true' name='Fly or Float'><viewpoints>{views}</viewpoints><active id='-1' /></window>" + "".join(
        f"<window class='worksheet' name={q(n)}><cards /></window>" for n in names)
    xml = (f"<?xml version='1.0' encoding='utf-8' ?>\n<workbook original-version='26.1' source-build='0.0.0 (0000.0.0.0)' source-platform='win' version='26.1' xmlns:user='http://www.tableausoftware.com/xml/user'>"
           f"<document-format-change-manifest><ManifestByVersion /></document-format-change-manifest><preferences />"
           f"<datasources><datasource hasconnection='false' inline='true' name='Parameters' version='18.1'><aliases enabled='yes' />{param_columns()}</datasource>"
           f"{''.join(datasource(t, schema[t]) for t in EXTRACTS)}</datasources><worksheets>{''.join(sheets)}</worksheets><dashboards>{dash}</dashboards><windows>{windows}</windows><explain-data enabled-for-viewer='false' extreme-values-enabled-for-all='false'><explanation-types /></explain-data></workbook>")
    if "--check" in sys.argv:
        validate(xml)
    with zipfile.ZipFile(HERE / "fly_or_float.twbx", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("fly_or_float.twb", xml)
        for t in EXTRACTS:
            z.write(HERE / "data" / f"{t}.csv", f"Data/{t}.csv")
    print("wrote tableau/fly_or_float.twbx")


def validate(xml: str) -> None:
    import urllib.request

    from lxml import etree

    xsd = urllib.request.urlopen(XSD, timeout=60).read().decode()
    # the XSD imports two namespaces with no location, so stub them
    stubs = {"http://www.tableausoftware.com/xml/user": ("user.xsd", "<xs:attributeGroup name='UserAttributes-AG'><xs:anyAttribute processContents='skip'/></xs:attributeGroup>"),
             "http://www.w3.org/XML/1998/namespace": ("xml.xsd", "<xs:attribute name='base' type='xs:anyURI'/>")}
    with tempfile.TemporaryDirectory() as tmp:
        for ns, (f, body) in stubs.items():
            Path(tmp, f).write_text(f"<xs:schema xmlns:xs='http://www.w3.org/2001/XMLSchema' targetNamespace='{ns}'>{body}</xs:schema>")
            xsd = xsd.replace(f'<xs:import namespace="{ns}"/>', f'<xs:import namespace="{ns}" schemaLocation="{f}"/>')
        Path(tmp, "twb.xsd").write_text(xsd)
        schema = etree.XMLSchema(etree.parse(Path(tmp, "twb.xsd")))
    if not schema.validate(etree.fromstring(xml.encode())):
        sys.exit("Workbook does not match the schema:\n" + "\n".join(e.message[:700] for e in list(schema.error_log)[:12]))
    print("workbook matches Tableau's 2026.1 schema")


if __name__ == "__main__":
    build()
