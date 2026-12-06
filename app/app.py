import sys
from pathlib import Path

import altair as alt
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from flyfloat import decision as d  # noqa: E402
from flyfloat.db import connect  # noqa: E402

st.set_page_config(page_title="Fly or Float", layout="centered")
A = d.assumptions()


@st.cache_data
def load():
    return connect().execute("SELECT * FROM value_density ORDER BY product, origin").df()


goods = load()
st.title("Fly or float?")
st.write("Flying costs more freight. Shipping by sea costs money only if being late does. This compares the two.")

left, right = st.columns(2)
product = left.selectbox("Product", sorted(goods["product"].unique()), index=sorted(goods["product"].unique()).index("Mice"))
origins = goods[goods["product"] == product]["origin"].tolist()
origin = right.selectbox("Made in", origins, index=origins.index("Vietnam") if "Vietnam" in origins else 0)
risk = st.slider("Chance of losing the sale if it goes by sea (%)", 0, 60, 15)
air = left.number_input("Air rate ($ per kg)", 1.0, 30.0, A["air_rate"], 0.25)
sea = right.number_input("Sea rate ($ per kg)", 0.05, 5.0, A["sea_rate"], 0.05)

with st.expander("More settings"):
    margin = st.slider("Gross margin (%)", 10, 80, round(A["gross_margin"] * 100)) / 100
    days = st.slider("Days saved by flying", 5, 50, int(A["days_saved"]))
    carry = st.slider("Cost of holding stock (% per year)", 0, 30, round(A["carrying_rate"] * 100)) / 100
    tariff = st.slider("New tariff that flying would beat (%)", 0, 40, 0) / 100

row = goods[(goods["product"] == product) & (goods["origin"] == origin)].iloc[0]
late = d.lateness_cost(risk / 100, margin, days, carry, tariff)
fly_cost, late_cost = (x * row.value_per_unit for x in (d.flight_premium(row.value_per_kg, air, sea), late))
fly = late_cost > fly_cost

st.subheader("Fly it" if fly else "Float it", divider="gray")
a, b, c = st.columns(3)
a.metric("Extra freight to fly, per unit", f"${fly_cost:,.2f}")
b.metric("Expected cost of shipping by sea", f"${late_cost:,.2f}")
c.metric("CO₂e if flown, per unit", f"{d.co2_per_unit(row.kg_per_unit, A['air_km'], A['air_co2']):.1f} kg",
         help="Vietnam to Los Angeles distance, UK government 2026 factor including high-altitude effects.")

table = goods[goods["origin"] == origin].copy()
table["break_even"] = [d.break_even_probability(d.flight_premium(v, air, sea), margin, days, carry, tariff) for v in table.value_per_kg]
bars = alt.Chart(table).mark_bar(color="#257de0", size=16, cornerRadiusEnd=4).encode(
    x=alt.X("break_even:Q", title="Chance of losing the sale at which flying pays", axis=alt.Axis(format="%")),
    y=alt.Y("product:N", sort="x", title=None, axis=alt.Axis(labelLimit=200)),
    tooltip=[alt.Tooltip("product", title="Product"), alt.Tooltip("break_even", title="Break-even", format=".0%"), alt.Tooltip("value_per_kg", title="Value per kg", format="$.0f")])
line = alt.Chart(alt.Data(values=[{"r": risk / 100}])).mark_rule(color="#f47230", strokeWidth=2).encode(x="r:Q")
st.markdown(f"**Everything from {origin}.** The orange line is your {risk}% risk. Fly what falls to the left of it.")
st.altair_chart((bars + line).properties(height=280))

with st.expander("Numbers behind the chart"):
    st.dataframe(table[["product", "value_per_unit", "kg_per_unit", "value_per_kg", "air_share", "break_even"]], hide_index=True, column_config={
        "product": "Product", "value_per_unit": st.column_config.NumberColumn("Value per unit", format="$%.2f"),
        "kg_per_unit": st.column_config.NumberColumn("Kg per unit", format="%.2f"), "value_per_kg": st.column_config.NumberColumn("Value per kg", format="$%.0f"),
        "air_share": st.column_config.NumberColumn("Flown today", format="percent"), "break_even": st.column_config.NumberColumn("Break-even risk", format="percent")})
st.caption("Product values and weights: US Census Bureau imports, median of the latest 12 months, all importers. Chinese keyboards are left out because that data is unreliable.")
