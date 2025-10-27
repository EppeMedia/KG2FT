import requests
from io import StringIO
import pandas as pd

ENDPOINT = "http://localhost:7200/repositories/rams_ontology"

# todo: ntagengerwa.nl
ONTOLOGY_PREFIX = "www.semanticweb.org/m.a.ntagengerwa/ontologies/2025/0/rams_ontology/"

FDEP_CHAIN_QUERY = f"""
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX : <http://{ONTOLOGY_PREFIX}>

SELECT ?component1 ?component2 ?system ?resource

WHERE {{

  %1

  ?component1 rdf:type :Component .
  ?component2 rdf:type :Component .
  # ?system rdf:type :Component .

  {{?component1 :outputsTo ?component2 .}} UNION {{ ?component2 :inputFrom ?component1 . }}

  ?component1 :has ?function1 .
  ?function1 rdf:type :Production .
  ?function1 :produces ?resource.

  ?component2 :has ?function2 .
  ?function2 rdf:type :Consumption .
  ?function2 :consumes ?resource .

  # ?component1 :partOf ?system .
  # ?component2 :partOf ?system .

  # FILTER (?system = :LubricationSystem) # TODO: remove this!
  # FILTER (?component2 = :Seat-TV-Audio-Video-Player) # TODO: remove this!
}}
"""
# todo: remove lubrication system filter!

REDUNDANCY_QUERY = f"""
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX : <http://{ONTOLOGY_PREFIX}>

SELECT ?source1 ?source2 ?sink ?resource

WHERE {{

  %1

  ?source1 :outputsTo ?sink .
  ?source2 :outputsTo ?sink .

  ?source1 :has ?function1 .
  ?function1 rdf:type :Production .
  ?function1 :produces ?resource.

  ?source2 :has ?function2 .
  ?function2 rdf:type :Production .
  ?function2 :produces ?resource.

  ?sink :has ?function3 .
  ?function3 rdf:type :Consumption .
  ?function3 :consumes ?resource .

  FILTER (?source1 != ?source2)
}}
"""

def fetch_fdep_chains(endpoint: str, source: str = None) -> pd.DataFrame:

    # Select only facts from the specified source
    query = FDEP_CHAIN_QUERY.replace("%1", '' if source is None else f'?component1 :fromSource "\\"{source}\\"".')

    params = {
        "query": query,
    }

    res = requests.post(endpoint, params)

    response_csv = res.text.replace('http://', '')

    return pd.read_csv(StringIO(response_csv))

def fetch_redundancies(endpoint: str, source: str = None) -> pd.DataFrame:

    # Select only facts from the specified source
    query = REDUNDANCY_QUERY.replace("%1", '' if source is None else f'?sink :fromSource "\\"{source}\\"".')

    params = {
        "query": query,
    }

    res = requests.post(endpoint, params)

    response_csv = res.text.replace('http://', '')

    return pd.read_csv(StringIO(response_csv))
