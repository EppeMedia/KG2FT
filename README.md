This project is available under AGPLv3.
For commercial use without AGPL obligations, contact us for a commercial license at m.a.ntagengerwa@gmail.com

The installation guide is written for UNIX-like machines. For Windows, the steps are similar but the commands do not necessarily apply.

# KG2FT: Knowledge Graphs to Fault Trees
This section describes the installation of backend infrastructure, i.e. the part that integrates and stores systems architecture in a knowledge graph (KG), and transforms that KG to fault trees (FTs).

## Installation
The infrastructure relies on the following services and tools to be available:

- Access to an endpoint with a SPARQL-enabled graph database. We prefer [GraphDB](https://www.ontotext.com/).
    - If you use any other SPARQL-enables database, make sure that the SPARQL endpoint suffix ('*/statements*') in `./adapters/capella_import.py` matches the API of that database (and that API should accept `application/x-www-form-urlencoded` SPARQL over HTTP)
    - You will need to make an empty database in GraphDB
- The [Graphviz CLI](https://graphviz.org/download/) on the host machine, with `dot` on your PATH
- Python 3.12 or newer

This is a Python project. Make a virtual environment in the project's root directory and install the dependencies listed in `./requirements.txt`:
    ```
    python3 -m venv .venv && source ./.venv/bin/activate
    pip install -r ./requirements.txt
    ```

## Running the tool
The tool expects a KG that conforms to the structure and the constraints presented in the Turtle file `./ontology/tdsc.ttl`. The ontology borrows from [gUFO](https://nemo-ufes.github.io/gufo/) for UFO classes and constraints.
**Currently, this file is out of sync! The backend and the Capella frontend are some versions ahead of this Turtle file (but they are in sync).**

Running the tool is done by invoking the `./kg2ft.py` scripts with the following usage:
```
python kg2ft.py [endpoint] [UUID_prefix] [?UUID].
```
Where *endpoint* is the URL to your graph database endpoint, and UUID_prefix is the ontology SPARQL prefix.
You may also specify the UUID of any capability to generate a single fault tree for. However, leaving this option out will result in FTs for all resource sinks.


# SysMLv2 to Fault Trees
`./sysmlv2ft.py` uploads a SysMLv2 model in textual notation to the knowledge graph. It supports the subset of SysMLv2 that is used in `./example`: part definitions with typed in/out ports, parts typed by those definitions, and connections between ports.
Every part becomes a component with one capability that carries the name of the part (spaces are replaced by hyphens). This capability consumes the items of the part's in ports, and produces the items of its out ports. Failure probabilities are not read from the model, and are set to 0.

To generate the fault tree of the example, with GraphDB running and a repository called `trash`:
```
python sysmlv2ft.py "example/Lycoming OH 320.sysml"
python kg2ft.py http://localhost:7200/repositories/trash http://www.semanticweb.org/m.a.ntagengerwa/ontologies/2025/0/trash/ http://www.semanticweb.org/m.a.ntagengerwa/ontologies/2025/0/trash/Drive-System
```

# Capella to Fault Trees
This frontend allows for the knowledge integration, and automatic synthesis and analysis of fault trees from Capella **logical** architectures.
The Capella to Fault Tree pipeline is jerry-rigged for prototype demonstrations. You will need a bit of patience to get this running on your machine.

## Installation
The building blocks are:

- The Capella IDE (Eclipse based, get it [here](https://mbse-capella.org/download.html))
- A Capella2FT Capella plugin (`./Capella2FT_1.0.0.202509301918.jar`)
- A glue script (`./capella2ft.sh`)
- The BFL query solver (grab it from [here](https://doi.org/10.5281/zenodo.10940255))

1. Go ahead and download and install the Capella IDE if you have not done so already.
2. Place the Capella2FT Capella plugin in the `dropins` directory of your Capella installation.
3. Download the BFL query solver, and create a virtual environment.
4. Copy `./.env.example` to `./.env`, and set `BFL_SOLVER_DIR` to the root folder of the BFL query solver. Both this project and the solver are expected to have their virtual environment in `.venv` in their root folder.
    ```
    cp .env.example .env
    ```
5. Install ./capella2ft.sh as `/usr/local/bin/capella2ft` with a symlink. The Capella plugin calls the script at exactly this location. You may need `sudo`.
    ```
    ln -s "$(pwd)/capella2ft.sh" /usr/local/bin/capella2ft
    ```
6. Lastly, set `KG2FT_ENDPOINT` and `KG2FT_ONTOLOGY_PREFIX` in `./.env` to point to your graph database.
    - `capella2ft.sh` reads `.env` automatically. If you run `capella2ft.py` or `sysmlv2ft.py` directly, load it into your shell first:
        ```
        set -a && source ./.env && set +a
        ```

## Partial BFL files
In this project, we introduce the Partial BFL (PBFL) file type. It's effectively a [BFL file](https://github.com/smnicoletti/BFL-Fault-Tree-Examples), without the [Galileo](https://www.cse.msu.edu/~cse870/Materials/FaultTolerant/manual-galileo.htm) part.
With PBFL, we can simply write queries in BFL syntax that are independent of any specific FT. This works, because we might not know the *structure* of the FT, but we know the *elements* since they are generated from the Capella elements.

An example PBFL file may have the following content:
> \forall Convert-Energy-Internal => Drive-Crankshaft-TLE;
> 
> \exists(Drive-Crankshaft-TLE && \vot[<2](Drive-Crankshaft-Internal, Provide-Sparks-Internal , Convert-Energy-Internal));

Each line in a PBFL file, ending with a semi-colon, is a query.

The Capella elements that can be used in these queries are **Logical Functions**, and they are referenced by their name.

### Referencing Capella elements in PBFL files

- Spaces in Capella element names are replaced by hyphens (e.g. the Capella function 'Convert Energy' is references with 'Convert-Energy' in PBFL).
- The basic event that corresponds to the failure of a Capella function is appended with '-Internal' (e.g. the basic event for the failure of the Capella function 'Convert Energy' is 'Convert-Energy-Internal').
- The PBFL filename corresponds to the hyphenated name of the Capella function that is the function under analysis. This will become the top-level event of the synthesized fault tree.
- The top-level event that corresponds to the failure of a Capella function is appended with '-TLE' (e.g. the top-level event for the failure of the Capella function 'Drive Crankshaft' is 'Drive-Crankshaft-TLE').

## Running the plugin
To run this pipeline, follow these steps:

1. Open Capella and go to the **Logical Architecture** diagram you want to generate a fault tree for.
2. In the project root directory, create a PBFL file.
    - The name of this file will determine the top-level event of the synthesized FT.
    - All queries in this file will be executed on the synthesized FT.
    - All PBFL files will result in a FT. I.e. creating additional PBFL files in the project root directory will result in synthesis and analysis of additional FTs.
3. Right-click anywhere in the diagram to open the context menu, and select "Upload model and Generate FTs".
4. A visualization of the synthesized FT will open in a PDF viewer window. Query output will be shown in Capella's Console view.
    - The generated DOT (Graphviz) file, PDF of the visualization, and Galileo file are in `./out` w.r.t. this project's root. They are **not** stored in the Capella project.
