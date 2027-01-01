[![Go to FDA website](https://open.fda.gov/img/gov-fda-new-white.svg)](https://www.fda.gov/)

[U.S. Department of Health and Human Services](http://www.hhs.gov/) **Food and Drug Administration**

## Drug Shortages Overview

[Drug Shortages](https://www.fda.gov/media/163858/download?attachment) can occur for many reasons, including manufacturing and quality problems, delays, and discontinuations. Manufacturers provide FDA with most drug shortage information, and the agency works closely with them to prevent or reduce the impact of shortages. When a shortage is listed as current on the Drug Shortage Database, the FDA is aware of the supply situation and is working with the manufacturers on efforts to mitigate the supply disruption. FDA also continues to work with manufacturers on shortage prevention efforts for drugs not yet listed on the Drug Shortage Database.

### Key Facts

- Source of the data:

[Drug Shortages](https://open.fda.gov/data/drugshortages)

- Changes to the source data:

openFDA annotates the original records with [special fields](https://open.fda.gov/apis/drug/drugshortages/searchable-fields/) and converts the data into JSON, which is a widely used machine readable format.

- Time period covered in this API:

2012 to 2026-12-31

- Frequency of API updates:

Daily


### Fields Harmonization

Different datasets use different unique identifiers, which can make it difficult to find the same drug in each dataset.

openFDA features harmonization on specific identifiers to make it easier to both search for and understand the drug products returned by API queries. These additional fields are attached to records in all categories, if applicable.

Review the chart below to better understand which fields are harmonized.

Device

Drug

Field

Drugs@FDA

Drug Shortages

Enforcement

Event

Label

NDC

manufacturer\_name

unii

product\_type

spl\_set\_id

route

generic\_name

brand\_name

product\_ndc

substance\_name

spl\_id

package\_ndc

application\_number

rxcui

pharm\_class\_moa

pharm\_class\_epc

pharm\_class\_cs

nui

pharm\_class\_pe

dosage\_form

is\_original\_packager

original\_packager\_product\_ndc

upc

Loading...

### Responsible use of the data

Do not rely on openFDA to make decisions regarding medical care. Always speak to your health provider about the risks and benefits of FDA-regulated products. We may limit or otherwise restrict your access to the API in line with our [Terms of Service](https://open.fda.gov/terms/)