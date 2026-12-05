# The Rising Tide

Seventy years of AI capability, and the incidents that followed.

A time-controlled visual story of reported AI incidents, set against an industry-wide trend in the computing power used to train AI since 1950. Working title.

**This is an experiment.** The data is incomplete, the categories are rough, and some details will be wrong. Treat it as a way to explore, not as an official count or assessment.

A personal exploration using public data. Not a product or position of AI Malaysia or any organisation.

## Disclaimer

This is a personal, experimental project. It is not a product, publication or position of AI Malaysia, the Government of Malaysia or any other organisation.

The incident and capability data belong to their original publishers, credited below, and are used under their respective licences. I do not own the data.

I make no representations or warranties about the accuracy, completeness, timeliness or reliability of the data or of this page. Incident summaries are simplified and may contain errors. Country, date and category assignments are approximate. Inclusion of an incident does not imply any finding of fault, liability or wrongdoing by anyone.

This page is for general information and exploration only. It is not legal, policy, investment or professional advice. Do not rely on it for decisions. Check the original sources.

Use of this page is at your own risk. To the extent permitted by law, I accept no liability for any loss arising from its use.

If you spot an error, please let me know through the feedback link on the page.

## What is here

- `site/` is what gets served: the page, styles, script, a social preview image, and `site/data/` (`tide.json`, `world.json`) built by the data script.
- `scripts/prepare_data.py` downloads the public sources and rebuilds `site/data/`. It is plain Python 3, standard library only, with no AI involved. It ends with a name check that fails the build if a lab, product or model name appears in the built files.
- `deploy/pull-deploy.example.sh` is a generic server-side pull script. Copy it and replace the placeholders. Do not commit passwords, keys or host-specific secrets.

The page includes a time slider from 1950 to today, a capability wave, a choropleth map of reported incidents per million internet users, a Malaysia and ASEAN filter, a principles lens based on the [OECD AI Principles](https://oecd.ai/en/ai-principles), and short case cards written from a fixed vocabulary, with no company, product, model or personal names.

These are reported incidents, so part of the rise reflects more attention, not only more harm. The curves moving together does not prove cause. Wider use of AI matters at least as much. The sources lean on English-language news, so some regions, including Malaysia and ASEAN, are likely undercounted.

The map shows where incidents get reported per internet user, not where harm happens. Blue does not mean a place is safe. Countries with fewer than five reports at the slider date, or with no reports, are shown in grey as not enough reports, never in blue. The colour scale uses five equal groups of countries that have at least five reports by the end of the data, so a few large counts do not wash the rest out. No country is ranked or scored.

## Licence

The **code** in this repository is released under the MIT License. See `LICENSE`.

The **data** stays under each source's own licence:

- AI Incident Database (incidents, classifications and duplicates in the official snapshots): [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Report article text is not used. See the project's [terms of use](https://incidentdatabase.ai/terms-of-use/).
- AIAAIC Repository, Incidents sheet: [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) and the project's [terms of use](https://www.aiaaic.org/aiaaic-repository/user-guide). This project is a personal, non-commercial public-interest exploration.
- Epoch AI, Data on AI Models (publication date and training compute only): [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Citation: Epoch AI, 'Data on AI Models'. Published online at epoch.ai. Retrieved from https://epoch.ai/data/ai-models.
- Natural Earth map data: public domain. Made with Natural Earth. Free vector and raster map data @ naturalearthdata.com.
- World Bank, World Development Indicators: population (SP.POP.TOTL) and individuals using the Internet (IT.NET.USER.ZS), used under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Attribution: World Bank. For each country, the latest year that has both figures is used.
- OECD AI Principles and MIT AI Risk Repository domains are credited on the page and used as a frame, not as a redistributed dataset.

Because the incident sources are share-alike, the derived incident dataset in `site/data/tide.json` is also shared under CC BY-SA 4.0. Changes from the sources include deduplication, harm and country coding, a principles mapping, rewritten generic summaries, a simplified, projected map, and a reporting rate per million internet users. See `site/data/LICENSE.txt`.

## How we calculate this

The map colours each country by reported incidents up to the slider date, per million internet users. Internet users are estimated from World Bank population and internet-use figures, using the latest year that has both for that country. A country with fewer than five reports at the current date, or with no reports, is shown in grey as not enough reports. A country with five or more reports but no usable internet-user figure is also grey, and the tooltip says so. The colour is a reporting rate, not a measure of harm or safety.

The large number at the top, the tide level (latest 12 months compared with 2015), and the fastest-rising harm are calculated in the page from the built incident list. The capability tide traces the largest reported training run up to each date, on a log scale.

## Rebuild the data

```bash
python3 scripts/prepare_data.py           # download fresh sources, then build
python3 scripts/prepare_data.py --offline # rebuild from data/raw only
```

Raw downloads stay in `data/raw/` and are not committed. The built files in `site/data/` are committed so the page can run without a refresh.

## Run locally

```bash
python3 -m http.server 8000 --directory site
```

Then open http://127.0.0.1:8000/ in a browser.

There is no backend. All behaviour runs in the page from the built JSON files.

## Headline metric

The large number at the top is a placeholder and is easy to swap. In `site/app.js`, set `HEADLINE` to `"gap"` (a new incident reported every X hours) or `"perWeek"`, or add another entry to `METRICS`.
