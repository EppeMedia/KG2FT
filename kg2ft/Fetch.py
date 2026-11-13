import requests
from io import StringIO
import pandas as pd

def sparql_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')

NEW_FETCH = f"""
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX : <%1>

SELECT ?r ?gamma ?g ?h ?k ?f ?alpha ?fFail ?gFail ?c%3

WHERE {{
  
  %2
  
  ?alpha rdf:type :Component.
  ?alpha :has ?f.
  ?f rdf:type :Capability.
  ?f :consumes ?r.
  ?f :failureProbability ?fFail.

  ?gamma rdf:type :Component.
  ?gamma :has ?g.
  ?g rdf:type :Capability.
  ?g :produces ?r.
  ?g :failureProbability ?gFail.

  ?inputinterface rdf:type :InputInterface.
  ?inputinterface :component ?alpha.
  ?inputinterface :channel ?c.
  ?inputinterface :component_capabilities ?f.
  ?inputinterface :channel_capabilities ?k.
    
  ?c rdf:type :Channel.
  ?c :accommodates ?r.
  ?c :has ?k.
    ?k rdf:type :Capability.
    ?k :produces ?r.
  ?c :has ?h.
    ?h rdf:type :Capability.
    ?h :consumes ?r.
    
  ?outputinterface rdf:type :OutputInterface.
  ?outputinterface :channel ?c.
  ?outputinterface :component ?gamma.
  ?outputinterface :channel_capabilities ?h.
  ?outputinterface :component_capabilities ?g.
%4
}}
"""

FDEP_CHAIN_QUERY = f"""
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX : <%1>

SELECT ?c1 ?c2 ?f1 ?f2 ?r

WHERE {{

  %2

  ?c1 rdf:type :Component.
  ?c2 rdf:type :Component.

  ?c1 :has ?f1.
  ?f1 rdf:type :Production.
  ?f1 :produces ?r.

  ?c2 :has ?f2.
  ?f2 rdf:type :Consumption.
  ?f2 :consumes ?r.
  
  ?r rdf:type :ResourceType.
    
  ?exchange rdf:type :ResourceExchange.
  ?f1 :provides ?exchange.
  ?exchange :item ?r.
  ?f2 :receives ?exchange.

  ?f1 :outputsTo ?f2.
}}
"""

NEW_REDUNDANCY = f"""
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX : <%1>

SELECT ?r ?gamma ?g ?h0 ?k0 ?nu ?m ?h1 ?k1 ?f ?alpha

WHERE {{
  
  %2
  
  ?alpha rdf:type :Component.
  ?alpha :has ?f.
  ?f rdf:type :Capability.
  ?f :consumes ?r.

  ?gamma rdf:type :Component.
  ?gamma :has ?g.
  ?g rdf:type :Capability.
  ?g :produces ?r.
    
  ?nu rdf:type :Component.
  ?nu :has ?m.
  ?m rdf:type :Capability.
  ?m :produces ?r.
  
  ?inputinterface0 rdf:type :InputInterface.
  ?inputinterface0 :component ?alpha.
  ?inputinterface0 :channel ?c0.
  ?inputinterface0 :component_capabilities ?f.
  ?inputinterface0 :channel_capabilities ?k0.
    
  ?c0 rdf:type :Channel.
  ?c0 :accommodates ?r.
  ?c0 :has ?k0.
    ?k0 rdf:type :Capability.
    ?k0 :produces ?r.
  ?c0 :has ?h0.
    ?h0 rdf:type :Capability.
    ?h0 :consumes ?r.
    
  ?outputinterface0 rdf:type :OutputInterface.
  ?outputinterface0 :channel ?c0.
  ?outputinterface0 :component ?gamma.
  ?outputinterface0 :channel_capabilities ?h0.
  ?outputinterface0 :component_capabilities ?g.
    
  # --- start redundant component ---
    
  ?inputinterface1 rdf:type :InputInterface.
  ?inputinterface1 :component ?alpha.
  ?inputinterface1 :channel ?c1.
  ?inputinterface1 :component_capabilities ?f.
  ?inputinterface1 :channel_capabilities ?k1.
    
  ?c1 rdf:type :Channel.
  ?c1 :accommodates ?r.
  ?c1 :has ?k1.
    ?k1 rdf:type :Capability.
    ?k1 :produces ?r.
  ?c1 :has ?h1.
    ?h1 rdf:type :Capability.
    ?h1 :consumes ?r.
    
  ?outputinterface1 rdf:type :OutputInterface.
  ?outputinterface1 :channel ?c1.
  ?outputinterface1 :component ?gamma.
  ?outputinterface1 :channel_capabilities ?h1.
  ?outputinterface1 :component_capabilities ?g.
}}
"""

REDUNDANCY_QUERY = f"""
PREFIX : <%1>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>

SELECT ?source1 ?source2 ?sink
    ?f1 ?f2 ?f3 ?r

WHERE {{

  %2

  ?source1 rdf:type :Component.
  ?source2 rdf:type :Component.
  ?sink rdf:type :Component.

  ?source1 :has ?f1.
  ?f1 rdf:type :Production.
  ?f1 :produces ?r.
    
  ?source2 :has ?f2.
  ?f2 rdf:type :Production.
  ?f2 :produces ?r.

  ?sink :has ?f3.
  ?f3 rdf:type :Consumption.
  ?f3 :consumes ?r.
  
  ?r rdf:type :ResourceType.
    
  ?exchange1 rdf:type :ResourceExchange.
  ?f1 :provides ?exchange1.
  ?exchange1 :item ?r.
  ?f3 :receives ?exchange1.

  ?f1 :outputsTo ?f3.
    
  ?exchange2 rdf:type :ResourceExchange.
  ?f2 :provides ?exchange2.  
  ?exchange2 :item ?r.
  ?f3 :receives ?exchange2.

  ?f2 :outputsTo ?f3.

  FILTER (?f1 != ?f2).
}}
"""

MANDATORY_QUERY = f"""
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX : <%1>

SELECT DISTINCT ?f ?g ?r

WHERE {{

  %2

  ?inputinterface rdf:type :InputInterface.
  ?inputinterface :component ?alpha.
  ?inputinterface :component_capabilities ?f.
  ?inputinterface :channel ?c.

  ?c rdf:type :Channel.
  ?c :accommodates ?r.

  ?outputinterface rdf:type :OutputInterface.
  ?outputinterface :channel ?c.
  ?outputinterface :component_capabilities ?g.

  ?g :mandatory true.
}}
"""

PORT_DELIVERIES = f"""
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX : <%1>

SELECT DISTINCT ?f ?g ?r ?p ?c

WHERE {{

  %2

  ?inputinterface rdf:type :InputInterface.
  ?inputinterface :component ?alpha.
  ?inputinterface :component_capabilities ?f.
  ?inputinterface :channel ?c.

  ?c rdf:type :Channel.
  ?c :accommodates ?r.

  ?outputinterface rdf:type :OutputInterface.
  ?outputinterface :channel ?c.
  ?outputinterface :component_capabilities ?g.

  OPTIONAL {{ ?inputinterface :port ?p. }}
}}
"""

ENABLES_QUERY = f"""
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX : <%1>

SELECT DISTINCT ?f ?g ?fFail ?gFail ?p

WHERE {{

  %2

  ?alpha rdf:type :Component.
  ?alpha :has ?f.
  ?f rdf:type :Capability.
  ?f :failureProbability ?fFail.

  ?g rdf:type :Capability.
  ?g :enables ?f.
  ?g :failureProbability ?gFail.

  OPTIONAL {{ ?g :enablesAt ?p. ?p :portOf ?f. }}
}}
"""

MODES_QUERY = f"""
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX : <%1>

SELECT DISTINCT ?mode ?region ?element

WHERE {{

  %2

  ?mode rdf:type :Mode.
  ?mode :inRegion ?region.

  OPTIONAL {{ ?element :availableIn ?mode. }}
}}
"""

CHANNEL_SELECT = " ?hFail ?kFail"
CHANNEL_OPTIONAL = """

  OPTIONAL { ?h :failureProbability ?hFail. }
  OPTIONAL { ?k :failureProbability ?kFail. }"""

def fetch_fdep_chains(endpoint: str, prefix: str, source: str = None, include_channels: bool = False) -> pd.DataFrame:

    # Select only facts from the specified source
    query_ = NEW_FETCH.replace("%1", prefix)
    query_ = query_.replace("%3", CHANNEL_SELECT if include_channels else "")
    query_ = query_.replace("%4", CHANNEL_OPTIONAL if include_channels else "")
    query = query_.replace("%2", '' if source is None else f'?alpha :fromSource "\\"{sparql_escape(source)}\\"".')

    params = {
        "query": query,
    }

    res = requests.post(endpoint, params)

    response_csv = res.text.replace('http://', '')

    return pd.read_csv(StringIO(response_csv))

def fetch_redundancies(endpoint: str, prefix: str, source: str = None) -> pd.DataFrame:

    # Select only facts from the specified source
    query_ = NEW_REDUNDANCY.replace("%1", prefix)
    query = query_.replace("%2", '' if source is None else f'?alpha :fromSource "\\"{sparql_escape(source)}\\"".')

    params = {
        "query": query,
    }

    res = requests.post(endpoint, params)

    response_csv = res.text.replace('http://', '')

    return pd.read_csv(StringIO(response_csv))

# Deliveries of resource r to consumer f from a producer g that is marked as mandatory (no backup).
def fetch_mandatory(endpoint: str, prefix: str, source: str = None) -> pd.DataFrame:

    # Select only facts from the specified source
    query_ = MANDATORY_QUERY.replace("%1", prefix)
    query = query_.replace("%2", '' if source is None else f'?alpha :fromSource "\\"{sparql_escape(source)}\\"".')

    params = {
        "query": query,
    }

    res = requests.post(endpoint, params)

    response_csv = res.text.replace('http://', '')

    return pd.read_csv(StringIO(response_csv))

# Every delivery of resource r from producer g to consumer f, with the input port p of f on which it arrives.
def fetch_port_deliveries(endpoint: str, prefix: str, source: str = None) -> pd.DataFrame:

    # Select only facts from the specified source
    query_ = PORT_DELIVERIES.replace("%1", prefix)
    query = query_.replace("%2", '' if source is None else f'?alpha :fromSource "\\"{sparql_escape(source)}\\"".')

    params = {
        "query": query,
    }

    res = requests.post(endpoint, params)

    response_csv = res.text.replace('http://', '')

    return pd.read_csv(StringIO(response_csv))

# Every pair of a capability g that enables a capability f (f cannot be performed without g, although g sends it no resource).
def fetch_enables(endpoint: str, prefix: str, source: str = None) -> pd.DataFrame:

    # Select only facts from the specified source
    query_ = ENABLES_QUERY.replace("%1", prefix)
    query = query_.replace("%2", '' if source is None else f'?alpha :fromSource "\\"{sparql_escape(source)}\\"".')

    params = {
        "query": query,
    }

    res = requests.post(endpoint, params)

    response_csv = res.text.replace('http://', '')

    return pd.read_csv(StringIO(response_csv))

# Every operating mode with its region, and the capabilities and channels that are only available in it.
def fetch_modes(endpoint: str, prefix: str, source: str = None) -> pd.DataFrame:

    # Select only facts from the specified source
    query_ = MODES_QUERY.replace("%1", prefix)
    query = query_.replace("%2", '' if source is None else f'?mode :fromSource "\\"{sparql_escape(source)}\\"".')

    params = {
        "query": query,
    }

    res = requests.post(endpoint, params)

    response_csv = res.text.replace('http://', '')

    return pd.read_csv(StringIO(response_csv))
