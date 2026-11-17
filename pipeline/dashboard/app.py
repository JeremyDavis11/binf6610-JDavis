# app.py - Dash app

# imports
import sys, sqlite3, os
import pandas as pd
from dash import Dash, html, dcc, callback, Input, Output, State, ctx
import dash_ag_grid as dag
from urllib.parse import parse_qs
import plotly.express as px

# command line arguments
DB = sys.argv[1]
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8050

# connect to database
con = sqlite3.connect(DB)

# runs table from week 9 q1
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "..", "db", "queries", "q1.sql")) as f:
    runs = pd.read_sql_query(f.read(), con)

# one link per run
links = []
for r in runs["run_id"]:
    links.append(html.Li(dcc.Link(r, href=f"/results?run={r}")))

# build home page runs table
grid = dag.AgGrid(id="runs-table",
           rowData=runs.to_dict("records"),
           columnDefs=[{"field": c} for c in runs.columns],
           columnSize = "sizeToFit")

# SQL query 1
sql1 = """
    SELECT samples.sample_id,
        run_samples.condition,
        samples.phenotype,
        samples.is_synthetic_phenotype
    FROM samples
    LEFT JOIN run_samples ON run_samples.sample_id = samples.sample_id
    WHERE run_samples.run_id = ?;
"""

# SQL query for plot-type
sql2 = """
    SELECT chrom,
        pos,
        ref,
        alt,
        qual,
        filter
    FROM variants
    WHERE variants.run_id = ?
"""

# SQL query for plot-position
sql3 = """
    SELECT pos
    FROM variants
    WHERE variants.run_id = ?
"""

# SQL query for plot-filter
sql4 = """
    SELECT filter
    FROM variants
    WHERE variants.run_id = ?
"""

# function for plot-type
def classifyType(row):
    if ',' in row["alt"]:
        return "multiallelic"
    elif len(row["ref"]) == 1 and len(row["alt"]) == 1:
        return "SNP"
    else:
        return "indel"


app = Dash(__name__, suppress_callback_exceptions=True)

# home page layout
app.layout = [
    html.Div(id="page"),
    dcc.Location(id="url")
]

# site columns for sites-table
site_cols = ["chrom", "pos", "ref", "alt", "qual", "filter"]

# build out pages
@callback(Output("page", "children"), Input("url", "pathname"), Input("url", "search"))
def show_page(pathname, search):
    if pathname == '/results':
        DB_con = sqlite3.connect(DB)
        run_id = parse_qs(search.lstrip("?"))["run"][0]
        # run table
        samples_df = pd.read_sql_query(sql1, DB_con, params=(run_id,))
        samples_table = dag.AgGrid(id = "samples-table",
                                   rowData = samples_df.to_dict("records"), 
                                   columnDefs=[{"field": c} for c in samples_df.columns],
                                   columnSize="sizeToFit")
        # plot-type
        variants_df = pd.read_sql_query(sql2, DB_con, params=(run_id,))
        variants_df["type"] = variants_df.apply(classifyType, axis=1)
        fig_type = px.pie(variants_df, names="type", title="How many SNPs, indels, and multiallelic sites?")
        plot_type = dcc.Graph(id="plot-type", figure=fig_type)
        # plot-position
        position_df = pd.read_sql_query(sql3, DB_con, params=(run_id,))
        fig_position = px.histogram(position_df, x="pos", title="Where along the region are the sites?", nbins=100)
        plot_position = dcc.Graph(id="plot-position", figure=fig_position)
        # plot-filter
        filter_df = pd.read_sql_query(sql4, DB_con, params=(run_id,))
        fig_filter = px.histogram(filter_df, x="filter",title="How many sites passed, and why did the others fail?")
        plot_filter = dcc.Graph(id="plot-filter", figure=fig_filter)
        # sites-table
        sites_table = dag.AgGrid(id = "sites-table",
                                 rowData=variants_df[site_cols].to_dict("records"),
                                 columnDefs=[{"field": c} for c in variants_df[site_cols].columns],
                                 columnSize="sizeToFit")
        # fill out the page
        return html.Div([html.H1(f'run {run_id}'), samples_table, plot_filter, plot_position, plot_type, sites_table])
    else:
        return html.Div([html.H1("Runs"), html.Ul(links), grid])


@callback(Output("sites-table", "rowData"),  
          Input("plot-type", "clickData"),
          Input("plot-filter", "clickData"), 
          State("url", "search"))
def selectSites(type_click, filter_click, search):
    select_con = sqlite3.connect(DB)
    run_id = parse_qs(search.lstrip("?"))["run"][0]
    df = pd.read_sql_query(sql2, select_con, params=(run_id,))
    df["type"] = df.apply(classifyType, axis=1)
    # click on plot filter
    if ctx.triggered_id == "plot-filter":
        clicked = filter_click["points"][0]["x"]
        df = df[df["filter"] == clicked]
    # click on plot type
    elif ctx.triggered_id == "plot-type":
        clicked = type_click["points"][0]["label"]
        df = df[df["type"] == clicked]
    # return the rows
    return df[site_cols].to_dict("records")


app.run(port=PORT, debug=True)