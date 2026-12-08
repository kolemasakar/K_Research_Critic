# K_Science Crossref metadata discovery candidate

The opt-in KRC worker uses the Crossref public REST API:
https://www.crossref.org/documentation/retrieve-metadata/rest-api/
and https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication

One GET to https://api.crossref.org/v1/works uses query.bibliographic, at most
eight rows, and select=DOI,title. The HTTP adapter does not follow redirects,
use environment proxies, send a contact address or key, or retry a failed
request. Response reads are bounded. DOI references are constructed locally
and not followed. No abstract, publisher content, access tokens, private
corpus or paid provider is used. The search and cross-project delivery both
remain off outside explicit host composition.

## Separate consent checks

Before any HTTP call the host must atomically claim the approved task, and
the exact scope must name provider_id=crossref-public-metadata. An existing
generic ResearchAgent grant is not a grant to send the question to Crossref.
Use a non-sensitive synthetic question for the first staging acceptance.
The continuing consent check also covers result creation; permission to read
the exact completed artifact is separate. Never reopen a consumed claim after
a failure or ambiguous worker stop merely because the provider call failed.

## Result and remaining gates

DOI links are bibliographic leads only. The draft includes them even if no
claim could be extracted. The audit marks METADATA_ONLY, no inspected
passages and zero independent verified evidence; the Critic verdict is
REVISE. This is not the full-source research operation. A provider error
does not masquerade as an empty successful search.

The offline acceptance uses a fixture that mimics Crossref, the actual KRC
ResearchAgent and Critic, private artifact storage and the actual K_Science
consumer. A separate staging acceptance must bind the existing durable
execution ledger and scoped read grant, exercise the real endpoint for the
approved synthetic question, record receipt of the exact bytes, reject a
late or duplicate execution, and verify rollback to default-off. No live
test or VM configuration is part of this commit.
