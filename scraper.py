#!/usr/bin/env python3
"""
Fashion listing scraper -> one normalized CSV/JSON.

Pulls EVERY product from each brand and sorts it into a category
automatically (see CATEGORY RULES below), so the website can filter by category.

Sites supported:
  - Shopify stores (Jaipur Handblock, Label Kanupriya): the public
    /products.json feed (all sizes, prices, stock, images).
  - Zlaata (custom site): parses its server-rendered "all products" pages.

Usage:
  pip install requests beautifulsoup4
  python scraper.py                 # scrape everything -> docs/products.json (site) + data/ (record)
  python scraper.py --renormalise   # re-apply category + colour rules, no scraping

Polite by default: checks robots.txt, 1.5s delay between requests,
identifies itself with a plain User-Agent.
"""
import argparse
import gzip
import html
import os
import csv
import json
import re
import sys
import time
from datetime import datetime, timezone
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

USER_AGENT = "Mozilla/5.0 (compatible; FashionAggregatorBot/0.1)"
DELAY_SEC = 1.5
TIMEOUT = 30

# ---------------------------------------------------------------------------
# BRANDS: one entry per brand. Add any Shopify brand with one line:
#   {"source": "Brand Name", "type": "shopify", "base": "https://brand.com"},
# ---------------------------------------------------------------------------
SOURCES = [
    {"source": "Jaipur Handblock", "type": "shopify", "base": "https://jaipurhandblock.in"},
    {"source": "Label Kanupriya", "type": "shopify", "base": "https://www.labelkanupriya.com"},
    {"source": "Ridhi Mehra", "type": "shopify", "base": "https://ridhimehra.com"},
    {"source": "Libas", "type": "shopify", "base": "https://www.libas.in"},
    {"source": "Aachho", "type": "shopify", "base": "https://www.aachho.com"},
    {"source": "House of Niav", "type": "shopify", "base": "https://houseofniav.com"},
    {"source": "Alaya by Stage3", "type": "shopify", "base": "https://alayabystage3.com"},
    {"source": "Lehenga Bazaar", "type": "shopify", "base": "https://lehengabazaar.co.in"},
    {"source": "Janasya", "type": "shopify", "base": "https://janasya.com"},
    {"source": "Phaelora", "type": "shopify", "base": "https://phaelora.in"},
    {"source": "Label S4U", "type": "shopify", "base": "https://label-s4u.com"},
    {"source": "Gulabo Jaipur", "type": "shopify", "base": "https://www.gulabojaipur.com"},
    {"source": "Pratapsons", "type": "shopify", "base": "https://pratapsons.com"},
    {"source": "AnarkaliSuit.in", "type": "shopify", "base": "https://anarkalisuit.in"},
    {"source": "Koskii", "type": "shopify", "base": "https://www.koskii.com"},       # custom front end: feed may be off
    {"source": "Nishorama", "type": "shopify", "base": "https://www.nishorama.com"}, # likely Shopify, unconfirmed
    {"source": "Subhvastra", "type": "shopify", "base": "https://subhvastra.in"},    # likely Shopify, unconfirmed
    {"source": "Aykaa", "type": "shopify", "base": "https://aykaa.in"},
    {"source": "Ethenika", "type": "shopify", "base": "https://ethenika.com"},
    {"source": "Mokosh", "type": "shopify", "base": "https://mokosh.in"},
    {"source": "Resha", "type": "shopify", "base": "https://www.reshaindia.in"},
    # Below: blocked AI readers, not checked yet. If one isn't Shopify, or its
    # robots.txt blocks all bots, the log says so and the run carries on.
    {"source": "Narayani Vastra", "type": "shopify", "base": "https://narayanivastra.in"},
    {"source": "House of Shrusha", "type": "shopify", "base": "https://houseofshrusha.com"},
    {"source": "Anayna", "type": "shopify", "base": "https://anayna.com"},
    {"source": "Idaho-o", "type": "shopify", "base": "https://idaho-o.com"},
    {"source": "Chhabra 555", "type": "shopify", "base": "https://www.chhabra555.com"},
    {"source": "Cotton Culture", "type": "shopify", "base": "https://www.cottonculture.co.in"},
    # Below: Shopify-style page addresses seen, platform not directly confirmed
    {"source": "Suta", "type": "shopify", "base": "https://suta.in"},
    {"source": "Okhai", "type": "shopify", "base": "https://okhai.org"},
    {"source": "Shobitam", "type": "shopify", "base": "https://shobitam.com"},
    {"source": "Kalki Fashion", "type": "shopify", "base": "https://in.kalkifashion.com"},  # India store, rupees (the main site shows $ abroad)
    {"source": "Posh Affair", "type": "shopify", "base": "https://poshaffair.co"},
    {"source": "Seher Jaipur", "type": "shopify", "base": "https://seherjaipur.com"},
    {"source": "The Gaima Label", "type": "shopify", "base": "https://thegaimalabel.com"},
    {"source": "Sheetal Batra", "type": "shopify", "base": "https://sheetalbatra.com"},
    {"source": "Idalia", "type": "shopify", "base": "https://www.idalia.in"},
    {"source": "Mansi Nagdev", "type": "shopify", "base": "https://mansinagdev.com"},
    {"source": "Misri", "type": "shopify", "base": "https://www.misri.in"},
    {"source": "Kalaloom", "type": "shopify", "base": "https://www.kalaloom.com"},
    {"source": "The Indian Ethnic Co", "type": "shopify", "base": "https://www.theindianethnicco.com"},
    {"source": "The Taram", "type": "shopify", "base": "https://www.thetaram.com"},
    {"source": "Gaia Coutures", "type": "shopify", "base": "https://gaiacoutures.com"},
    {"source": "Begum Pret", "type": "shopify", "base": "https://begumpret.com"},
    {"source": "Ranna Gill", "type": "shopify", "base": "https://rannagill.co.in"},
    {"source": "VNH Naidu Hall", "type": "shopify", "base": "https://vnhnaiduhall.com"},
    {"source": "Aarke by Ritu Kumar", "type": "shopify", "base": "https://aarke.ritukumar.com"},  # platform unconfirmed
    {"source": "Farida Gupta", "type": "shopify", "base": "https://faridagupta.com"},
    {"source": "Tjori", "type": "shopify", "base": "https://www.tjori.com"},
    {"source": "Utsav Bazar", "type": "shopify", "base": "https://utsavbazar.com"},
    {"source": "Xavielle", "type": "shopify", "base": "https://xavielle.com"},
    {"source": "Silai Studio", "type": "shopify", "base": "https://www.silaistudio.com"},
    {"source": "Aurelia", "type": "shopify", "base": "https://shopforaurelia.com"},
    {"source": "Lakshita", "type": "shopify", "base": "https://www.lakshita.com"},
    {"source": "Autumn Lane", "type": "shopify", "base": "https://autumnlane.in"},
    {"source": "Weavekala", "type": "shopify", "base": "https://weavekala.com"},
    {"source": "Bunai", "type": "shopify", "base": "https://www.bunai.com"},
    # Below: platform not confirmed - the run log shows if any fail
    {"source": "Kalmkari", "type": "shopify", "base": "https://kalmkari.in"},
    {"source": "House of Kari", "type": "shopify", "base": "https://houseofkari.in"},
    {"source": "Trendia", "type": "shopify", "base": "https://trendia.co"},
    {"source": "Kalpraag", "type": "shopify", "base": "https://kalpraag.com"},
    {"source": "Kisah", "type": "shopify", "base": "https://kisah.in"},
    {"source": "Pink Fort", "type": "shopify", "base": "https://pinkfort.co"},
    {"source": "Ensemble", "type": "shopify", "base": "https://www.ensembleindia.com"},
    {"source": "The Fashion Station", "type": "woocommerce", "base": "https://www.thefashionstation.in"},  # WordPress shop
    {"source": "Pluch Designs", "type": "shopify", "base": "https://www.pluchdesigns.com"},
    {"source": "Pastels and Pop", "type": "shopify", "base": "https://pastelsandpop.com"},
    {"source": "The Far Store", "type": "shopify", "base": "https://thefarstore.com"},
    {"source": "Sanskritam", "type": "shopify", "base": "https://mysanskritam.com"},
    {"source": "Suvasa", "type": "shopify", "base": "https://suvasa.in"},
    {"source": "House of Jamoti", "type": "shopify", "base": "https://houseofjamoti.com"},
    {"source": "Anokherang", "type": "shopify", "base": "https://www.anokherang.com"},
    {"source": "Origani", "type": "shopify", "base": "https://origanilife.com"},
    # platform not confirmed:
    {"source": "Aravalii", "type": "shopify", "base": "https://www.aravalii.com"},
    {"source": "Taroob", "type": "shopify", "base": "https://taroob.com"},
    {"source": "Divena", "type": "shopify", "base": "https://divenaworld.com"},
    {"source": "Khamaj", "type": "shopify", "base": "https://khamajindia.com"},
    # Below: platform not confirmed - the run log shows if any fail
    {"source": "Jaipur Kurti", "type": "shopify", "base": "https://jaipurkurti.com"},
    {"source": "Aramya", "type": "shopify", "base": "https://aramya.in"},
    {"source": "Garden Vareli", "type": "shopify", "base": "https://www.gardenvareli.com"},
    {"source": "Soch", "type": "shopify", "base": "https://www.soch.com"},
    {"source": "Varanga", "type": "shopify", "base": "https://varanga.in"},
    {"source": "Karaj Jaipur", "type": "shopify", "base": "https://www.karajjaipur.com"},
    {"source": "Noor Bahar", "type": "shopify", "base": "https://noorbahar.com"},
    {"source": "Global Desi", "type": "shopify", "base": "https://www.globaldesi.in"},
    {"source": "Vaayu", "type": "shopify", "base": "https://vaayu.co.in"},
    {"source": "Chidiyaa", "type": "shopify", "base": "https://chidiyaa.com"},
    {"source": "Ganga Fashions", "type": "shopify", "base": "https://gangafashions.com"},
    {"source": "Krami", "type": "shopify", "base": "https://www.kramiindia.com"},
    {"source": "Heritage", "type": "shopify", "base": "https://www.heritageofficial.com"},
    {"source": "Saadaa", "type": "shopify", "base": "https://saadaa.in"},
    {"source": "Vastranand", "type": "shopify", "base": "https://www.vastranand.in"},
    {"source": "iTokri", "type": "shopify", "base": "https://itokri.com"},
    {"source": "Kisseh", "type": "shopify", "base": "https://kisseh.in"},
    {"source": "Handme", "type": "shopify", "base": "https://handme.co.in"},
    {"source": "Calmna", "type": "woocommerce", "base": "https://www.calmna.com"},  # not Shopify (23 Nov: products.json failed)
    {"source": "Ragavi", "type": "shopify", "base": "https://www.ragavi.in"},
    {"source": "The Balaji Creation", "type": "woocommerce", "base": "https://thebalajicreation.in"},  # not Shopify (23 Nov: products.json failed)
    {"source": "Mangalmay", "type": "shopify", "base": "https://shopmangalmay.com"},
    {"source": "Teejh", "type": "shopify", "base": "https://www.teejh.com"},
    {"source": "Shrus", "type": "shopify", "base": "https://shrus.com"},
    {"source": "Manis Fashion", "type": "shopify", "base": "https://www.manisfashionshnk.com"},
    {"source": "Moolchand Mill", "type": "shopify", "base": "https://moolchandmill.com"},
    {"source": "Lashkaraa", "type": "shopify", "base": "https://www.lashkaraa.in"},
    {"source": "Palam Silk", "type": "shopify", "base": "https://www.palamsilk.com"},
    {"source": "Neerus", "type": "shopify", "base": "https://www.neerus.com"},
    {"source": "Store No 6", "type": "shopify", "base": "https://www.storeno6.com"},
    # added 4 Nov: shawls, dupattas, phulkari (platform not checked; the run log shows OK/FAILED per brand)
    {"source": "The Shawl Studio", "type": "shopify", "base": "https://theshawlstudio.in"},
    {"source": "Pashtush", "type": "shopify", "base": "https://pashtush.in"},
    {"source": "Sikh Accessories", "type": "woocommerce", "base": "https://sikhaccessories.com",
     "keep": r"^(?!.*\b(kirpans?|kripans?|siri\s?sahib|gatras?|swords?|talwars?|daggers?|knives|knife)\b)"},  # whole shop since 25 Dec (Garima); only blades left out
    {"source": "Dupatta Bazaar", "type": "shopify", "base": "https://www.dupattabazaar.com"},
    {"source": "Gaatha", "type": "shopify", "base": "https://shop.gaatha.com"},
    {"source": "Rana Phulkari", "type": "shopify", "base": "https://ranaphulkari.com"},
    {"source": "The Amritsar Store", "type": "shopify", "base": "https://theamritsarstore.com"},
    {"source": "The Yarn Story", "type": "shopify", "base": "https://theyarnstory.com"},
    {"source": "Vastrasar", "type": "shopify", "base": "https://vastrasar.com"},
    {"source": "Gulbhahar", "type": "shopify", "base": "https://www.gulbhahar.com"},
    {"source": "Pashmoda", "type": "shopify", "base": "https://pashmoda.com"},
    {"source": "Teenbaan", "type": "shopify", "base": "https://teenbaan.com"},
    {"source": "Kinche", "type": "shopify", "base": "https://www.kinche.com"},
    {"source": "Odhni", "type": "shopify", "base": "https://shopodhni.in"},
    {"source": "Phulkari Store", "type": "woocommerce", "base": "https://phulkari.store"},  # /shop URL: likely WordPress
    {"source": "Kelin", "type": "shopify", "base": "https://kelin.in"},  # added 19 Nov; platform not checked
    {"source": "Thenmozhi Designs", "type": "shopify", "base": "https://thenmozhidesigns.com"},  # added 21 Nov; platform not checked
    {"source": "Unrush", "type": "shopify", "base": "https://shopunrush.com"},  # added 21 Nov; platform not checked
    {"source": "Yezwe", "type": "shopify", "base": "https://yezwe.com"},  # added 21 Nov; platform not checked
    {"source": "Dash and Dot", "type": "shopify", "base": "https://www.dashanddot.com"},  # added 21 Nov; platform not checked
    # added 17 Dec: brands from the top-200 check; platform confirmed by the 'Check new brand sites' workflow
    {"source": "Phlar", "type": "shopify", "base": "https://www.phlar.com"},  # phlar.in redirects here
    {"source": "Gulab Chand Prints", "type": "shopify", "base": "https://gulabchand.com"},  # gulabchandprints.com redirects here
    # added 24 Dec: d2c.guru ethnic-wear list; feed confirmed by the 'Check new brand sites' workflow
    {"source": "Ethnic9", "type": "shopify", "base": "https://ethnic9.com"},
    {"source": "Bunavat", "type": "shopify", "base": "https://bunavat.com"},
    {"source": "Forsarees", "type": "shopify", "base": "https://www.forsarees.com"},
    {"source": "Hansh Couture", "type": "shopify", "base": "https://hanshcouture.com"},
    {"source": "Khaehs", "type": "woocommerce", "base": "https://khaehs.in"},
    {"source": "InduBindu", "type": "shopify", "base": "https://www.indubindu.com"},
    {"source": "Antar-Agni", "type": "shopify", "base": "https://antar-agni.com"},
    {"source": "Label NOBO", "type": "shopify", "base": "https://labelnobo.com"},
    {"source": "Rustic Blends", "type": "shopify", "base": "https://rusticblends.in"},
    {"source": "369", "type": "shopify", "base": "https://shop369.in"},
    {"source": "Kaladhar", "type": "shopify", "base": "https://mykaladhar.com"},
    {"source": "BL Fabric", "type": "shopify", "base": "https://blfabric.com"},
    {"source": "Naksh", "type": "shopify", "base": "https://www.nakshforyou.com"},
    {"source": "Gulaal", "type": "shopify", "base": "https://www.gulaalcreations.com"},
    {"source": "Kala Creation", "type": "woocommerce", "base": "https://kalacreation.in"},
    {"source": "Auruhfy", "type": "shopify", "base": "https://auruhfy.com"},
    {"source": "Lovely Lady", "type": "shopify", "base": "https://lovely-lady.com"},
    {"source": "House of Armuse", "type": "shopify", "base": "https://houseofarmuse.com"},
    {"source": "House of Tuti", "type": "shopify", "base": "https://houseoftuti.com"},
    {"source": "Gehen", "type": "shopify", "base": "https://gehen.in"},
    {"source": "Vraj Bhoomi", "type": "shopify", "base": "https://vrajbhoomi.in"},
    {"source": "House of Ayuda", "type": "shopify", "base": "https://www.houseofayuda.com"},
    {"source": "Vannam", "type": "shopify", "base": "https://www.vannamclothing.com"},
    {"source": "Kaalvaish", "type": "shopify", "base": "https://www.kaalvaish.in"},
    {"source": "Indian Peacock", "type": "shopify", "base": "https://www.indianpeacock.com"},
    {"source": "Satraag", "type": "shopify", "base": "https://satraag.com"},
    {"source": "Shades of India", "type": "shopify", "base": "https://shadesofindia.com"},
    {"source": "Osaa by Adarsh", "type": "shopify", "base": "https://www.osaa.in"},
    {"source": "Heritage Bazaar", "type": "woocommerce", "base": "https://heritagebazaar.org"},
    {"source": "Byogi", "type": "shopify", "base": "https://byogi.store"},
    {"source": "Rawayi", "type": "shopify", "base": "https://rawayi.com"},
    {"source": "BANANA labs", "type": "shopify", "base": "https://bananalabs.in"},
    {"source": "Cippele", "type": "shopify", "base": "https://www.cippele.com"},
    {"source": "The Banarasi Style", "type": "woocommerce", "base": "https://thebanarasistyle.in"},  # added 25 Dec, feed checked
    {"source": "Sacred Weaves", "type": "shopify", "base": "https://www.sacredweaves.com"},  # Banarasi, added 25 Dec, feed checked
    {"source": "Aura Benaras", "type": "shopify", "base": "https://aurabenaras.com"},  # Banarasi, added 25 Dec, feed checked
    {"source": "HolyWeaves", "type": "shopify", "base": "https://www.holyweaves.com"},  # Banarasi, added 25 Dec, feed checked
    {"source": "Kankatala", "type": "shopify", "base": "https://kankatala.com"},  # Banarasi, added 25 Dec, feed checked
    {"source": "UT Sarees", "type": "shopify", "base": "https://utsarees.in"},  # Banarasi, added 25 Dec, feed checked
    {"source": "The Usee Shop", "type": "shopify", "base": "https://theuseeshop.com"},  # Banarasi, added 25 Dec, feed checked
    {"source": "Shanti Banaras", "type": "shopify", "base": "https://shantibanaras.com"},  # Banarasi, added 25 Dec, feed checked
    {"source": "House of Raisons", "type": "shopify", "base": "https://raisons.co.in"},  # Banarasi, added 25 Dec, feed checked
    {"source": "Sumangal Banaras", "type": "shopify", "base": "https://sumangalbanaras.com"},  # Banarasi, added 25 Dec, feed checked
    {"source": "Vandana Sarees", "type": "shopify", "base": "https://vandanasarees.com"},  # Banarasi, added 25 Dec, feed checked
    {"source": "Mohsin Textiles", "type": "shopify", "base": "https://mohsintextiles.com"},  # Banarasi, added 25 Dec, feed checked
    {"source": "Silk Kothi", "type": "shopify", "base": "https://www.silkkothi.com"},  # Banarasi, added 25 Dec, feed checked
    {"source": "Weaver Street", "type": "shopify", "base": "https://weaverstreet.in"},  # Banarasi, added 25 Dec, feed checked
    {"source": "Khinkhwab", "type": "shopify", "base": "https://khinkhwab.com"},  # Banarasi, added 25 Dec, feed checked
    {"source": "Shades of Benares", "type": "shopify", "base": "https://shadesofbenares.com"},  # Banarasi, added 25 Dec, feed checked
    {"source": "Banarasi.com", "type": "woocommerce", "base": "https://www.banarasi.com"},  # Banarasi, added 25 Dec, feed checked
    {"source": "Banaras Silks", "type": "shopify", "base": "https://banarassilks.com"},  # Banarasi, added 25 Dec, feed checked
    {"source": "DrapeMall", "type": "shopify", "base": "https://drapemall.com"},  # silk sarees (Kanjeevaram/Paithani/Ikat), added 25 Dec, feed checked
    {"source": "House of Hind", "type": "shopify", "base": "https://houseofhind.com"},  # silk sarees (Kanjeevaram/Paithani/Ikat), added 25 Dec, feed checked
    {"source": "Panjavarnam", "type": "shopify", "base": "https://panjavarnam.com"},  # silk sarees (Kanjeevaram/Paithani/Ikat), added 25 Dec, feed checked
    {"source": "Pochampally Sarees", "type": "shopify", "base": "https://pochampallysarees.com"},  # silk sarees (Kanjeevaram/Paithani/Ikat), added 25 Dec, feed checked
    {"source": "Unnati Silks", "type": "shopify", "base": "https://www.unnatisilks.com"},  # silk sarees (Kanjeevaram/Paithani/Ikat), added 25 Dec, feed checked
    {"source": "Very Much Indian", "type": "shopify", "base": "https://www.verymuchindian.com"},  # silk sarees (Kanjeevaram/Paithani/Ikat), added 25 Dec, feed checked
    {"source": "Only Paithani", "type": "shopify", "base": "https://onlypaithani.com"},  # silk sarees (Kanjeevaram/Paithani/Ikat), added 25 Dec, feed checked
    {"source": "Kanakavalli", "type": "shopify", "base": "https://kanakavalli.com"},  # silk sarees (Kanjeevaram/Paithani/Ikat), added 25 Dec, feed checked
    {"source": "RmKV", "type": "shopify", "base": "https://rmkv.com"},  # silk sarees (Kanjeevaram/Paithani/Ikat), added 25 Dec, feed checked
    {"source": "Kumaran Silks", "type": "shopify", "base": "https://kumaransilks.com"},  # silk sarees (Kanjeevaram/Paithani/Ikat), added 25 Dec, feed checked
    {"source": "Rewa Handloom", "type": "shopify", "base": "https://rewahandloom.com"},  # Chanderi/Maheshwari/Jamdani, added 25 Dec, feed checked
    {"source": "Rehwa Society", "type": "shopify", "base": "https://rehwasociety.org"},  # Chanderi/Maheshwari/Jamdani, added 25 Dec, feed checked
    {"source": "Balaram Saha", "type": "shopify", "base": "https://balaramsaha.com"},  # Chanderi/Maheshwari/Jamdani, added 25 Dec, feed checked
    {"source": "Anvi Couture", "type": "shopify", "base": "https://anvicouture.com"},  # Chanderi/Maheshwari/Jamdani, added 25 Dec, feed checked
    {"source": "Yuvani Vesture", "type": "shopify", "base": "https://www.yuvanivesture.com"},  # Chanderi/Maheshwari/Jamdani, added 25 Dec, feed checked
    {"source": "Tahiliya", "type": "shopify", "base": "https://tahiliya.com"},  # Chikankari/Phulkari/Kashmiri, added 25 Dec, feed checked
    {"source": "Noorkari", "type": "shopify", "base": "https://noorchikankari.in"},  # Chikankari/Phulkari/Kashmiri, added 25 Dec, feed checked
    {"source": "Paramount Chikan", "type": "shopify", "base": "https://paramountchikan.com"},  # Chikankari/Phulkari/Kashmiri, added 25 Dec, feed checked
    {"source": "Label Aishwaryrika", "type": "shopify", "base": "https://shoplabelaishwaryrika.com"},  # Chikankari/Phulkari/Kashmiri, added 25 Dec, feed checked
    {"source": "Label Jiyani", "type": "shopify", "base": "https://labeljiyani.com"},  # Chikankari/Phulkari/Kashmiri, added 25 Dec, feed checked
    {"source": "Meiraas", "type": "woocommerce", "base": "https://meiraas.com"},  # Chikankari/Phulkari/Kashmiri, added 25 Dec, feed checked
    {"source": "Kashmiri Pheran", "type": "shopify", "base": "https://www.kashmiripheran.com"},  # Chikankari/Phulkari/Kashmiri, added 25 Dec, feed checked
    {"source": "Luxuries of Kashmir", "type": "shopify", "base": "https://www.luxuriesofkashmir.com"},  # Chikankari/Phulkari/Kashmiri, added 25 Dec, feed checked
    {"source": "Wazir C", "type": "shopify", "base": "https://wazirc.com"},  # Chikankari/Phulkari/Kashmiri, added 25 Dec, feed checked
    {"source": "Weavers Villa", "type": "shopify", "base": "https://www.weaversvilla.com"},  # Chikankari/Phulkari/Kashmiri, added 25 Dec, feed checked
    {"source": "The Jaipur Studio", "type": "shopify", "base": "https://thejaipurstudio.com"},  # block print, added 25 Dec, feed checked
    {"source": "RASA Jaipur", "type": "shopify", "base": "https://rasajaipur.com"},  # block print, added 25 Dec, feed checked
    {"source": "Khamir", "type": "shopify", "base": "https://shop.khamir.org"},  # Kutch crafts, added 25 Dec, feed checked
    {"source": "RajiRamniq", "type": "shopify", "base": "https://rajiramniq.com"},  # zardozi/hand embroidery, added 25 Dec, feed checked
    {"source": "Madhubani Paints", "type": "shopify", "base": "https://www.madhubanipaints.com"},  # hand-painted Madhubani, added 25 Dec, feed checked
    {"source": "Charkhatales", "type": "shopify", "base": "https://charkhatales.com"},  # khadi, added 25 Dec, feed checked
    # added 25 Dec: designer labels for the Luxe section (feeds checked)
    {"source": "Amit Aggarwal", "type": "shopify", "base": "https://www.amitaggarwal.com"},
    {"source": "Dhruv Kapoor", "type": "shopify", "base": "https://dhruvkapoor.com"},
    {"source": "JADE by Monica and Karishma", "type": "shopify", "base": "https://www.jadebymk.com"},
    {"source": "Jayanti Reddy", "type": "shopify", "base": "https://jayantireddy.com"},
    {"source": "Kresha Bajaj", "type": "shopify", "base": "https://kreshabajaj.com"},
    {"source": "Mishru", "type": "shopify", "base": "https://www.mishru.com"},
    {"source": "Nikasha", "type": "shopify", "base": "https://nikasha.com"},
    {"source": "Payal Singhal", "type": "shopify", "base": "https://www.payalsinghal.com"},
    {"source": "Rimzim Dadu", "type": "shopify", "base": "https://www.rimzimdadu.com"},
    {"source": "Rohit Bal", "type": "shopify", "base": "https://rohitbal.com"},
    {"source": "Seema Gujral", "type": "shopify", "base": "https://seemagujral.com"},
    {"source": "Shantanu & Nikhil", "type": "shopify", "base": "https://shantnunikhil.com"},
    {"source": "Torani", "type": "shopify", "base": "https://www.torani.in"},
    {"source": "Varun Bahl", "type": "shopify", "base": "https://varunbahl.com"},
    {"source": "Itrh", "type": "shopify", "base": "https://itrh.co"},
    {"source": "Aisha Rao", "type": "shopify", "base": "https://aisharao.com"},
    {"source": "Punit Balana", "type": "shopify", "base": "https://www.punitbalana.in"},
    {"source": "Gaurav Gupta", "type": "shopify", "base": "https://gauravguptastudio.com"},
    {"source": "The House of Rare", "type": "shopify", "base": "https://thehouseofrare.com"},
    {"source": "Prashanti Sarees", "type": "shopify", "base": "https://prashantisarees.com"},
    {"source": "Fabindia", "type": "shopify", "base": "https://fabindia.com"},
    {"source": "Miss Mosa", "type": "shopify", "base": "https://missmosa.in"},
    {"source": "House of Chikankari", "type": "shopify", "base": "https://houseofchikankari.in"},
    {"source": "W for Woman", "type": "shopify", "base": "https://wforwoman.com"},
    {"source": "Peachmode", "type": "shopify", "base": "https://peachmode.com"},
    {"source": "Cottonworld", "type": "shopify", "base": "https://cottonworld.net"},
    {"source": "Bullionknot", "type": "shopify", "base": "https://bullionknot.com"},
    {"source": "House of Zelena", "type": "shopify", "base": "https://houseofzelena.com"},
    {"source": "bAbli", "type": "shopify", "base": "https://babli.in"},
    {"source": "Bunaai", "type": "shopify", "base": "https://bunaai.com"},
    {"source": "Banarasee", "type": "shopify", "base": "https://banarasee.in"},
    {"source": "Pothys", "type": "shopify", "base": "https://pothys.com"},
    {"source": "Masakali.Co", "type": "shopify", "base": "https://shopmasakali.co"},
    {"source": "Rustorange", "type": "shopify", "base": "https://rustorange.com"},
    {"source": "House of Masaba", "type": "shopify", "base": "https://houseofmasaba.com"},
    {"source": "Kalyan Silks", "type": "shopify", "base": "https://kalyansilks.com"},
    {"source": "Fashor", "type": "shopify", "base": "https://fashor.com"},
    {"source": "Lavanya The Label", "type": "shopify", "base": "https://lavanyathelabel.com"},
    {"source": "House of Sal", "type": "shopify", "base": "https://houseofsal.com"},
    {"source": "The CAI Store", "type": "shopify", "base": "https://thecaistore.com"},
    {"source": "Shree", "type": "shopify", "base": "https://byshree.com"},
    {"source": "Sujatra", "type": "shopify", "base": "https://sujatra.com"},
    {"source": "Madras Sarees", "type": "shopify", "base": "https://madrassarees.com"},
    {"source": "Basanti Kapde aur Koffee", "type": "shopify", "base": "https://basantikekapde.com"},
    {"source": "Singhania's", "type": "shopify", "base": "https://singhanias.in"},
    {"source": "Nazrana Chikan", "type": "shopify", "base": "https://nazranachikan.com"},
    {"source": "Papa Don't Preach", "type": "shopify", "base": "https://papadontpreach.com"},
    {"source": "Jodi", "type": "shopify", "base": "https://thejodilife.com"},
    {"source": "Studio Virupa", "type": "shopify", "base": "https://studiovirupa.com"},
    {"source": "Chowkhat", "type": "shopify", "base": "https://chowkhat.com"},
    {"source": "Label Aarna", "type": "shopify", "base": "https://labelaarna.com"},
    {"source": "Rain & Rainbow", "type": "shopify", "base": "https://rainandrainbow.com"},
    {"source": "Style Jaipur", "type": "shopify", "base": "https://stylejaipur.com"},
    {"source": "SALT Attire", "type": "shopify", "base": "https://saltattire.com"},
    {"source": "Cottons Jaipur", "type": "shopify", "base": "https://cottonsjaipur.com"},
    {"source": "Pinklay", "type": "shopify", "base": "https://pinklay.com"},
    {"source": "The Handlooms", "type": "shopify", "base": "https://thehandlooms.com"},
    {"source": "Taruni", "type": "shopify", "base": "https://taruni.in"},
    {"source": "Ambraee", "type": "shopify", "base": "https://ambraee.com"},
    {"source": "GoSwadeshi", "type": "shopify", "base": "https://goswadeshi.in"},
    {"source": "Amrut", "type": "shopify", "base": "https://amrut.co"},
    {"source": "Label Shaurya Sanadhya", "type": "shopify", "base": "https://shauryasanadhya.com"},
    {"source": "Sayali Rajadhyaksha Sarees", "type": "shopify", "base": "https://sayalirajadhyakshasarees.com"},
    {"source": "Pomcha Jaipur", "type": "shopify", "base": "https://pomchajaipur.com"},
    {"source": "Vhaan Ethnic Craft", "type": "shopify", "base": "https://vhaan.in"},
    {"source": "Sand by Shirin", "type": "shopify", "base": "https://sandbyshirin.com"},
    {"source": "Saphed", "type": "shopify", "base": "https://saphed.com"},
    {"source": "Chique", "type": "shopify", "base": "https://chiqueofficial.com"},
    {"source": "Gillori", "type": "shopify", "base": "https://gillori.com"},
    {"source": "Gazal Gupta", "type": "shopify", "base": "https://gazalgupta.in"},
    {"source": "Dressfolk", "type": "shopify", "base": "https://dressfolk.com"},
    {"source": "Shop Karishma", "type": "shopify", "base": "https://shopkarishma.com"},
    {"source": "Saundh", "type": "shopify", "base": "https://saundh.com"},
    {"source": "Sundarii Handmade", "type": "shopify", "base": "https://sundariihandmade.com"},
    {"source": "Bombay Selections", "type": "shopify", "base": "https://bombayselections.in"},
    {"source": "Tanhai", "type": "shopify", "base": "https://tanhai.in"},
    {"source": "Bhama Designs", "type": "shopify", "base": "https://bhamadesigns.com"},
    {"source": "Manan", "type": "shopify", "base": "https://manandesign.com"},
    {"source": "Zibaa", "type": "shopify", "base": "https://zibaa.in"},
    {"source": "Shubh Kala", "type": "shopify", "base": "https://shubhkalastore.com"},
    {"source": "Nalli", "type": "shopify", "base": "https://nalli.com"},
    {"source": "Manish Malhotra", "type": "shopify", "base": "https://manishmalhotra.in"},
    {"source": "Pakke Dhaage", "type": "shopify", "base": "https://pakkedhaage.in"},
    {"source": "Fabcurate", "type": "shopify", "base": "https://fabcurate.com"},
    {"source": "Ethnic Plus", "type": "shopify", "base": "https://ethnicplus.in"},
    {"source": "Ada Chikan", "type": "shopify", "base": "https://adachikan.com"},
    {"source": "G3+", "type": "shopify", "base": "https://g3fashion.com"},
    {"source": "Kashmir Box", "type": "shopify", "base": "https://kashmirbox.com"},
    {"source": "Mavuri", "type": "shopify", "base": "https://mavuris.com"},
    {"source": "Shreekama", "type": "shopify", "base": "https://shreekama.com"},
    {"source": "Tarun Tahiliani", "type": "shopify", "base": "https://taruntahiliani.com"},
    {"source": "Sarha Sarees", "type": "shopify", "base": "https://sarha.in"},
    {"source": "Royal Anarkali", "type": "woocommerce", "base": "https://royalanarkali.com"},
    {"source": "Sansmaran", "type": "shopify", "base": "https://sansmaran.com"},
    {"source": "The Chikan Label", "type": "shopify", "base": "https://thechikanlabel.com"},
    {"source": "YourLibaas", "type": "shopify", "base": "https://yourlibaas.com"},
    {"source": "Khatri Jamnadas", "type": "shopify", "base": "https://khatrijamnadas.com"},
    {"source": "Lazree Sarees", "type": "shopify", "base": "https://lazreesarees.com"},
    {"source": "Rahul Mishra", "type": "shopify", "base": "https://rahulmishra.in"},
    {"source": "Chhapa", "type": "shopify", "base": "https://chhapa.in"},
    {"source": "Ekaya", "type": "shopify", "base": "https://ekaya.in"},
    {"source": "Meena Bazaar", "type": "shopify", "base": "https://mbz.in"},
    {"source": "Riyaasat", "type": "shopify", "base": "https://riyaasat.in"},
    {"source": "Swtantra", "type": "shopify", "base": "https://swtantra.com"},
    {"source": "BharatSthali", "type": "shopify", "base": "https://bharatsthali.com"},
    {"source": "Clio Silks", "type": "shopify", "base": "https://cliosilks.com"},
    {"source": "Label DC", "type": "shopify", "base": "https://labeldc.com"},
    {"source": "Raw Mango", "type": "shopify", "base": "https://rawmango.com"},
    {"source": "Mimosa", "type": "shopify", "base": "https://mimosa.in"},
    {"source": "Kalanjali", "type": "shopify", "base": "https://kalanjali.com"},
    {"source": "Tikhi Imli", "type": "shopify", "base": "https://tikhiimli.com"},
    {"source": "Abhishti", "type": "shopify", "base": "https://abhishti.com"},
    {"source": "Sajke", "type": "shopify", "base": "https://sajke.in"},
    {"source": "Pink Cactii", "type": "shopify", "base": "https://pinkcactii.com"},
    {"source": "Shivani Nirupam", "type": "shopify", "base": "https://shivaninirupam.com"},
    {"source": "Anavila", "type": "woocommerce", "base": "https://anavila.com"},
    {"source": "Nicobar", "type": "shopify", "base": "https://nicobar.com"},
    {"source": "Indigene", "type": "shopify", "base": "https://indigenecraft.com"},
    {"source": "Kamaali", "type": "shopify", "base": "https://kamaali.in"},
    {"source": "Tilfi", "type": "shopify", "base": "https://tilfi.com"},
    {"source": "Sundari Silks", "type": "shopify", "base": "https://sundarisilks.com"},
    {"source": "HMR Handlooms", "type": "shopify", "base": "https://hmrhandlooms.com"},
    {"source": "Weavekaari", "type": "shopify", "base": "https://weavekaari.com"},
    {"source": "Sootkari", "type": "shopify", "base": "https://sootkari.com"},
    {"source": "WeaverStory", "type": "shopify", "base": "https://weaverstory.com"},
    {"source": "Tilohri", "type": "shopify", "base": "https://tilohri.com"},
    {"source": "Haus of Handmade", "type": "shopify", "base": "https://hausofhandmade.com"},
    {"source": "Rutambhara", "type": "shopify", "base": "https://rutambhara.com"},
    {"source": "Rashika Mittal", "type": "shopify", "base": "https://rashikamittal.com"},
    {"source": "Indian Silk House", "type": "shopify", "base": "https://indiansilkhouseagencies.com"},
    {"source": "Desi Butik", "type": "shopify", "base": "https://desibutik.com"},
    {"source": "Kalamandir", "type": "shopify", "base": "https://kalamandir.com"},
    {"source": "House of Mist", "type": "shopify", "base": "https://houseofmist.in"},
    {"source": "IbisFab", "type": "shopify", "base": "https://ibisfab.com"},
    {"source": "Shopmulmul", "type": "shopify", "base": "https://shopmulmul.com"},
    {"source": "Zlaata", "type": "zlaata",
     "urls": ["https://www.zlaata.com/zlaata-india/all",
              "https://www.zlaata.com/zlaata-india/all-accessories"]},
]

# ---------------------------------------------------------------------------
# CATEGORIES on the site. What a product IS is decided in _what() below (garment words);
# who it is for (Women / Men / Kids) in classify() and settle().
# ---------------------------------------------------------------------------
CATEGORIES = ["Kurta sets", "Fabrics & unstitched suits", "Co-ord sets", "Kurtas", "Dresses", "Tops & shirts",
              "Pants", "Skirts", "Lehengas", "Sarees", "Jackets & overlays", "Dupattas", "Footwear", "Jewellery", "Bags",
              "Nightwear & loungewear", "Menswear", "Kidswear", "Innerwear", "Home & gifts", "Accessories", "Other"]
# Still detected (so kids/men pieces don't land in Kurtas etc.) but never
# saved or shown on the site.
EXCLUDED_CATEGORIES = {"Innerwear", "Home & gifts"}  # 25 Dec: men's and kids' wear stay, under the Gender filter
# Brands removed from SOURCES whose old rows must be dropped from the record.
REMOVED_SOURCES = {"Style Union", "Hunar Hatti"}  # Kisah, Kalpraag back 25 Dec: no brand is removed for selling menswear
# A style whose own tags include exactly "Men"/"Menswear" (and no women tag) is menswear,
# even when the title doesn't say so. Whole tags only, never part of a tag.
_MEN_TAGS = {"men", "mens", "men's", "menswear", "man", "for men", "male", "gents", "groomwear", "groom wear"}
_WOMEN_TAGS = {"women", "womens", "women's", "womenswear", "woman", "ladies", "female", "for women"}


_KIDS_TAGS = {"kids", "kid", "kidswear", "kids wear", "children", "childrens", "child", "baby", "infant", "toddler", "boys", "boy"}


def tagged_kidswear(tags, sizes="", title=""):
    """Brand's own tags: only kids (no women tag), tagged Boys, or tagged kids with no adult size
    (kids' age sizes like "2-3 Y" are dropped by the size step, so the size list is empty)."""
    if _KIDS_TAG_RX.search(tags or ""):
        return True
    if _GIRLS_TAG_RX.search(tags or "") and not adult_sized(sizes) and not re.search(r"\bwom[ae]n", title or "", re.I):
        return True
    t = {x.strip().lower() for x in (tags or "").split("|")}
    if re.search(r"\bbaby\b", title or "", re.I) and not _BABY.search(title):
        t -= {"baby"}   # Kankatala splits "Baby Pink" into tags "Baby" and "Pink": 275 sarees were under Kids
    if not (t & _KIDS_TAGS):
        return False
    return not (t & _WOMEN_TAGS) or bool(t & {"boys", "boy"}) or not (sizes or "").strip()


# Kids lines named inside longer tags (23 Nov photo review): Aachho "kidswear-size" / "Little Joys",
# Aurelia "8 12 years ethnic set" / "girls ethnic set" / "festive wear for girls".
_KIDS_TAG_RX = re.compile(r"(?<![a-z])(kids?wear[- ]size|little joys|\d{1,2}\s*-?\s*\d{1,2}\s*(years|yrs))(?![a-z])", re.I)
# girls' sets: only when the title doesn't say women ("girls wear" is an SEO tag on women's kurtas at Jaipur Handblock)
_GIRLS_TAG_RX = re.compile(r"(?<![a-z])(girls?\s+(salwar|ethnic|festive|kurta|lehenga)|(wear|sets?)\s+for\s+girls)(?![a-z])", re.I)


# Men word anywhere in the brand's tags/product type ("festive-shoot2-men", "Mens Diwali'25",
# "RTS-MEN", type "Menswear"), with no women/unisex word in tags, type or title.
_MEN_RX = re.compile(r"(?<![a-z])(men|mens|men's|men’s|menswear|gents)(?![a-z])", re.I)
_WOMEN_RX = re.compile(r"(?<![a-z])(women|womens|women's|women’s|womenswear|woman|ladies|lady|female|"
                       r"unisex|girls?|her|she)(?![a-z])", re.I)


def tagged_menswear(tags, ptype="", title=""):
    t = {x.strip().lower() for x in (tags or "").split("|")}
    if t & _MEN_TAGS and not (t & _WOMEN_TAGS):
        return True
    s = f"{tags or ''}|{ptype or ''}"
    return bool(_MEN_RX.search(s)) and not _WOMEN_RX.search(s + "|" + (title or ""))

_KIDS_WORD = re.compile(r"\bkids?\b|\bkids?\s?wear\b|\bgirls?\b|\bboys?\b|\binfants?\b|\btoddlers?\b|\bcrib\b|\bbaby\s?wear\b", re.I)
_MEN_WORD = re.compile(r"\bmen'?s?\b|\bmale\b|\bgents\b", re.I)
# "Flower Girl", "bib style", a "Girls Kurta Sets" tag: style names, not children's wear, when the product comes in M / L / XL
_KIDS_SURE = re.compile(r"\bkids?\b|\bkids?\s?wear\b|\bboys?\b|\bgirls\b|\binfants?\b|\btoddlers?\b|\bjuniors?\b|\bbaby\s+(girl|boy)s?\b|"
                        r"\bnew\s?born\b|\b(yrs?|years?|months?)\b", re.I)
# Women's garments: a men's word next to them is a code ("Silk Saree ... PV MEN 231") or a style name ("Pathani Silk Saree", "Chola Gown")
_WOMENS_GARMENT = re.compile(r"\bsarees?\b|\bsaris?\b|\bgowns?\b|\bkurtis?\b", re.I)
# Sets for two: shown under both Women and Men (Garima, 25 Dec)
_COUPLE = re.compile(r"\b(his|him)\s*(and|&|n)\s*hers?\b|\bbride\b.*\bgroom\b|\bmen'?s?\s*(and|&)\s*women", re.I)
_COUPLE_TYPE = re.compile(r"\b(his|him)\s*(and|&|n)\s*hers?\b|\bcouples?\b", re.I)


def adult_sized(sizes):
    return len({"M", "L", "XL", "XXL", "3XL"} & set((sizes or "").split("|"))) >= 2


_SOURCE_KEEP = {c["source"]: re.compile(c["keep"], re.I) for c in SOURCES if c.get("keep")}

# Zlaata's own category (from its product URLs) -> our category
ZLAATA_CATEGORY = {
    "kurta-set": "Kurta sets", "co-ords": "Co-ord sets", "kurtas-kurtis": "Kurtas",
    "dresses": "Dresses", "tops-tunics": "Tops & shirts", "bottoms": "Pants",
    "lehengas": "Lehengas", "overlays": "Jackets & overlays",
    "hair": "Accessories", "bags-pouches": "Accessories", "gameboard": "Accessories",
    "keychain": "Accessories", "all-accessories": "Accessories",
}

SKIP_TYPES = re.compile(r"gift ?card|e-?gift|insurance|shipping|donation", re.I)


# ---------------------------------------------------------------------------
# Product identification (rewritten 22 Nov after Garima's audit).
# 1. Blocks first (title + brand's product type): innerwear, men's garments,
#    baby items, home goods, gift hampers, services and test listings.
# 2. Then find WHAT the product is from its garment words, not just any word:
#    "Saree Fall" is a fall, "Combo of 3 Dupattas" is dupattas, "Kurta with
#    Palazzo & Dupatta" is a kurta set, "Set of 2 towels" is a multipack.
# Hand fixes: data/category_overrides.json {"<product url>": "<category>"}.
# ---------------------------------------------------------------------------
_R = lambda p: re.compile(p, re.I)
# "Tank Top with Inbuilt Bra", "Saree with Petticoat" and bralette tops are what the brand sells as tops and sarees; a type of just "Bralette" is innerwear
_INNERWEAR = _R(r"\binner\s?wear\b|\bcamisole\s+inners?\b|\binners\s+for\b|(?<!inbuilt\s)(?<!in-built\s)(?<!built-in\s)(?<!with\s)\bbras?\b(?!\s+bag)|\bbrassieres?\b|\bshape\s?wear\b|\bshapers?\b|(?<!with\s)\bpetticoats?\b|\bin[- ]?skirts?\b|"
                r"\bunder[- ]?skirts?\b|\blingerie\b|\bpant(y|ies)\b|\bsweat\s?pads?\b|\bdress\s?shields?\b|\bintimacy\b|"
                r"\bthermals?\b|\bvests?\b(?=.*\b(inner|thermal|cotton\s+vest)\b)")
_BRALETTE_TYPE = _R(r"^\W*bralettes?\W*$")
_MEN_GARMENT = _R(r"\bsherwanis?\b|\bkurta\s?(pyjama|pajama|payjama)s?\b|\bpathani\b|\bachkans?\b|\bjodhpuri\b|"
                  r"\bbandh\s?galas?\b|\bturbans?\b|\bpagri\b|\bsafa\b|\bdastar\b|\bpatkas?\b|\bparnas?\b|\bdumall?as?\b|\bkirpans?\b|\bgatra\b|"
                  r"\bnihang\b|\bchola\b(?!\s+gown)|\bangavasth?i?rams?\b|\bkanduvas?\b|\bdhotis?\b.*\b\d+\s?x\s?\d|\bfor\s+him\b|\bgroom\b|\bdulha\b|\bhis\s*(and|&|n)\s*hers?\b|\bnehru\s+jacket\b(?=.*\bmen\b)")
# "Safa" / "Dastar" are also style names ("Safa Skirt Set", "Safa Muslin Kurti") and a side tie, tie-up or tie & dye is
# not a necktie: these words only count when no garment is named next to them (25 Dec, clothes were landing in Accessories).
_NAME_WORDS = _R(r"\b(safa|dastar|pagri|pagdi)\b")
_NOT_NECKTIE = _R(r"\b(side|front|neck|shoulder|back|waist)[\s-]+ties?\b|\b(bow|hair)\s+ties?\b|\bties?\s*(&|and|n)?\s*-?\s*dye[ds]?\b|\btie[\s-]?ups?\b")


def _names_garment(text):
    return any(_G[k].search(text) for k in ("lehenga", "saree", "material", "kurta", "suit", "top", "bottom", "dupatta", "dress", "jacket", "coord", "piece3", "night")) \
        or bool(re.search(r"\bfrocks?\b|\bpavadai\b|\bfabric\b|\bt-?shirts?\b", text, re.I))


def _no_name_words(text):
    rest = _NAME_WORDS.sub(" ", text)
    return rest if rest != text and _names_garment(rest) else text


# "Baby" is mostly a colour or motif ("Baby Pink", "Baby Butti", "Baby Powder"): it means a child only next to a child's item
_BABY = _R(r"\bbab(y|ies)\b(?!\s*(pink|blue?|yellow|green|doll|lilac|peach|powder|rose|blush|olive|lavend[ae]r|butt[ai]|boot[ai]))(?=.*\b(girls?|boys?|rompers?|frocks?|vests?|cribs?|muslin|onesies?|swaddles?|booties|fancy|tees?)\b)|\bnapp(y|ies)\b|\bnew\s?born\b|\bbibs?\b(?!\s*(style|neck|yoke|kaftan|shirt|top|dress|kurta|blouse|detail))|\bjhabla\b|\boh\s+baby\b")
_BABY_TYPE = _R(r"\bbab(y|ies)\b(?!\s*(pink|blue?|yellow|green|doll|lilac|peach|powder|rose|blush|olive|lavend[ae]r|butt[ai]|boot[ai]))")   # the brand files it under "Baby Hats"
# Baby care, not clothing (25 Dec: "3 Piece" nappies were showing as kurta sets once kids' wear came back)
# Not a product to buy on its own (Garima's cheapest-first check, 25 Dec): test listings, add-on services, gift wrap, spare parts
_NOT_PRODUCT = _R(r"^\W*(\w+\s+)?test(ing)?\b(?!ed)|\btest-\d|\btest\s+(products?|qr|items?|orders?|listings?)\b|\(\s*test\s*\)|\btesting\b|\bproduct\s+test\b|\bnot\s+for\s+sale\b|"
                  r"\(\s*add[- ]?ons?\b|^(?!.*\bwith\b).*\badd[- ]?ons?\s*$|^\W*add[- ]?on\b|_addon_|\bnormal\s+to\s+ready\b|\boptional\s+services?\b|\bspecial\s+requests?\b|\bsweetn?e?ne?rs?\b|\bkhandsari\b|\btooth\s?brush|\bconserves?\b|\bvathals?\b|\bvadams?\b|\bneti\s+sutra\b|\bcontribution\b|\bcan[- ]?can\s+attached\b|\bfalls?\s*(&|and)\s*edging\b|\bedge\s*(&|and)\s*falls?\b|"
                  r"\brs\.?\s?\d+\s+extra\b|\bblouse\s+cups?\b|\bgift\s?wrap\w*|\bwrapping\s+(sheets?|papers?)\b|\bpaper\s+gift\s+bags?\b|"
                  r"^\W*rubber\s+soles?\W*$|\bkolhapuri\s+naal\b|\bdog\s+(collars?|accessor\w+|leash\w*)\b")
# Also colour and style names ("Amaranth Pink Saree", "Stevia Winter Dress", "Gift Box Packaging"): these only count when nothing we sell is named
_NOT_PRODUCT_WEAK = _R(r"\b(packaging|stevia|amaranth)\b")


def not_a_product(title, ptype):
    ptype = re.sub(r"(?i)^\W*add[- ]?ons?\W*$", "", ptype or "")
    return any(_NOT_PRODUCT.search(x) or (_NOT_PRODUCT_WEAK.search(x) and not _what(_NOT_PRODUCT_WEAK.sub(" ", f"{title or ''} {ptype}"))) for x in (title or "", ptype))


_SERVICE_TYPE = _R(r"^\W*(services?|tailoring\s+options?)\W*$")   # the brand's own type: "Saree Rolling" (Tailoring option)
_SWIM = _R(r"\bswim\s?(wear|suits?)\b|\bbikinis?\b")   # Garima, 25 Dec: stays on the site, all in Other
# Slips worn under a kurta or saree are innerwear, like petticoats (not slip dresses, slip-on shoes or non-slip soles)
_SLIP = _R(r"\b(long|short|cotton|kurt[ai]|saree|full|half|camisole|inner|combo)\s+slips?\b(?![- ]?(on|dress|gown|skirt|top|style))|\bslips?\s+(combo|set|pack)\b|\bslips\b(?![- ]?ons?\b)")
_BABY_CARE = _R(r"^(?!.*\bbags?\b).*?(?:\boh\s+baby\b|\bdiapers?\b|\bnapp(y|ies)\b(?!\s+bags?)|\bswaddles?\b|\bbi[bp][- ]vests?\b|\b(infant|baby)\s+(towels?|cloths?|blankets?|wipes?|bibs?)\b)")
_HOME = _R(r"\b(bed\s?(cover|sheet|spread)s?|bedsheets?|cushions?(\s+covers?)?|pillows?(\s+covers?)?|curtains?|"
           r"table\s?(cover|runner|cloth|linen|mat)s?|napkins?(\s+rings?)?|towels?|quilts?|dohars?|razai|blankets?|coasters?|"
           r"rugs?|dhurries?|aprons?(?!\s*neck)|wall\s?hangings?|home\s?decor|placemats?|torans?|mugs?|diar(y|ies)|notebooks?|"
           r"stationery|candles?|planters?|trays?|boxes|baskets?|lamps?|frames?|rumala|throws?|gift\s?box(es)?|running\s+fabric|"
           r"rakhis?|serums?|creams?|gels?|under\s?eye|kajal|sindoor|lipsticks?|moisturi[sz]ers?|face\s?(wash|packs?|masks?)|soaps?|lip\s?balms?|perfumes?|(?:eau\s+de\s+)?parfums?|colognes?|body\s?mists?|attars?|"
           r"fragrances?|body\s?(oil|lotion|butter)|hair\s?oil|skin\s?care|skincare|glow\s?boosters?|greeting\s?cards?|"
           r"paintings?|scrolls?|brass|wooden|diyas?|idols?|dinner\s?sets?|plates?|bowls?|tea\s?cos(y|ies)|"
           r"bath\s?robes?|candles?|wax|scented|incense|agarbattis?|dhoop|kumkum|vases?|showpieces?|figurines?|wind\s?chimes?|"
           r"christmas|decorations?|wreaths?|boards?|chopping|carafes?|karaffe|decanters?|bottles?|fridge|handle\s?covers?|"
           r"toys?|dolls?|puzzles?|games?|pens?|journals?|planners?|calendars?|stickers?|pooja|puja|chowki|ornaments?|ghee\s?pots?|pots?|thali|bookmarks?|magnets?|key\s?holders?)\b")
_FOOD = _R(r"\b(rakhis?|christmas|santa|podi|pickles?|masalas?|spices?|chutneys?|honey|ghee|"
           r"tea|coffee|snacks?|sweets|namkeen|papad|ayurvedic|shampoos?|conditioners?|hair\s?oils?|body\s?oils?|scrubs?|serums?|hydra\s?treat|desks?|barware|flasks?|dining)\b")
_NONSALE = _R(r"^\W*(\d+\s+)?test(\s+test)*\W*$|\b(at|for)\s+just\s+(₹|rs)|\bon\s+orders\s+above\b|\bgift\s?wraps?\b|\bhampers?\b|^(?!.*\bwith\b).*\b(stitching|tailoring|alteration)\b|\bsample\s+sarees?\b|\bworking\s+bar\b|\be-?gift\b|\bgift\s?cards?\b")
_FOOT_RX = _R(r"\b(jut+is?|juti|mojr?is?|mojaris?|mojdis?|khussas?|nagras?|peshawaris?|bellies|loafers?|mules|sandals?|heels|"
              r"shoes?|kolhapuris?|footwear|slippers?|chappals?|sneakers?|boots?|wedges|stilettos?|flip[- ]?flops?)\b")
_SANDAL_COLOUR = _R(r"\b(silks?|cotton|sarees?|dupattas?|dupp?att?as?|stoles?|wool|khadi|chanderi|tissue|lawn|tussar|georgette|organza|chiffon|linen|crepe|satin|pavadai|materials?|ittar)\b")


class _FOOTWEAR:
    """"Sandal" is also a colour: "Red & Sandal Kora Silk Cotton" is not a shoe."""
    @staticmethod
    def search(text):
        if _SANDAL_COLOUR.search(text or ""):
            text = re.sub(r"\bsandal\b", " ", text, flags=re.I)
        return _FOOT_RX.search(text or "")


_JEWELLERY = _R(r"\b((?:steel|iron|sarbloh|brass|copper|sikh|singh|khalsa)\s+(?:\w+\s+)?karas?|jewell?e?ry|jewelry|oxidi[sz]ed|earr?ings?|jhumkas?|jhumkis?|studs|necklaces?|chokers?|bangles?|bracelets?|"
                r"kadas?|(?<!napkin\s)(?<!key\s)rings?(?!\s+shawl)|finger\s?rings?|anklets?|payals?|nose\s?(pins?|rings?)|maang\s?tikkas?|ha+th\s?phool|neck\s?pieces?|(?<!ribbed\s)cuffs?|pendants?|kundan|polki)\b")
_JEWEL_ITEM = _R(r"\b(neck\s?pieces?|ha+th\s?phool|cuffs|hand\s?cuffs?|earr?ings?|jhumk[ai]s?|necklaces?|chokers?|bangles?|bracelets?|rings?(?!\s+shawl)|anklets?|pendants?|maang\s?tikkas?)\b")
_BAGS = _R(r"\b(bags?|bum\s?bags?|handbags?|potlis?|clutch(es)?|totes?|wallets?|purses?|pouch(es)?|slings?|backpacks?|satchels?|batuas?|"
           r"(laptop|i-?pad|tablet|mobile)\s?(sleeves?|covers?|cases?))\b")
_ACC_FIRST = _R(r"\b(kangh?as?|hair|sc?run?chies?|scranchies?|specs?\s+(?:wraps?|covers?)|crochet\s+gajras?|spec\s?chains?|clips?|bows?|neck\s?warmers?|bag\s?charms?|key\s?(chains?|rings?)|keychains?|"
                r"spectacle|chashma|eyewear|sunglasses)\b")
_BAG_ETC = _R(r"\b(hair|scrunchies?|clips?|masks?|keychains?|belts?|socks|"
              r"caps?|hats?|visors?|gloves|umbrellas?(?!\s+(?:kaft\w*|frill|sleeves?|dress\w*|skirts?|kurta\w*|cut))|brooch(es)?|latkans?|tassels?)\b")
_FABRIC = _R(r"\bfabrics?\b|\b(running|yardage)\b|\bby\s+the\s+met(er|re)\b|\bper\s+met(er|re)\b|\bwidth\s*-?\s*\d+\s*in\b")
_SAREE_ADDON = _R(r"\b(sarees?|saris?)\s+(falls?|pins?|brooch(es)?|tassels?|belts?|covers?|bags?|clips?|organi[sz]ers?|holders?)\b|"
                  r"\b(sarees?|saris?|pallu)\s+(safety\s+pins?|keep\s+safe)\b|\b(falls?|pico)\s+(for\s+)?(sarees?|saris?)\b")

# garment words: what the product is made of
_G = {
    "lehenga": _R(r"\bl[ea]h[ea]?n?gh?a|\bghagh?ras?\b|\bchaniya\b|\blaa?cha\b"),
    "saree": _R(r"\bsar(ee|i)s?\b(?!\s+drape\s+skirt)"),
    "material": _R(r"\bdress\s?materials?\b|\bsuit\s?(materials?|pieces?|fabric)\b|\bunstitched\b|\bsemi[- ]?stitched\b"),
    "kurta": _R(r"\b(kurtas?|kurtis?|anarkalis?|kameez|angrakhas?|ka+ftans?|chaugas?|afghani(?!.*\b(?:rings?|earrings?|necklaces?|pendants?|chokers?|bangles?|bracelets?|jhumkas?)\b)(?!\s+(pants?|trousers?|salwars?|shalwars?|bottoms?))|chogas?|pherans?|phirans?)\b"),
    "suit": _R(r"\bpant\s?suits?\b|\b(salwar\s+)?suits?\b|\bpatiala\b"),
    "top": _R(r"\b(tops?|shirts?|polos?(?!\s+(?:season|print|blue\s+mini|mocha))|shackets?|body\s?suits?|leotards?|sweaters?|sweatshirts?|pullovers?|hoodies?|tunics?|blouses?|"
              r"crop(?!\s+(?:(?!with\b|and\b|&)\S+\s+){0,3}(?:pants?|trousers?|jeans|leggings?|bottoms?|palazzos?|joggers?)\b)|peplums?|bustiers?|bralettes?|corsets?|camis?|tees?|t-shirts?|cholis?)\b"),
    "bottom": _R(r"\b(pants?|palazzos?|plazzos?|pallazos?|trousers?|sharara|gharara|salwar|churidars?|skirts?|sarongs?|dhoti|leggings?|track\s?pants?|"
                 r"culottes?|shorts|skorts?|pyajamas?|payjamas?|jeans|bottoms?|farshi|farsi|tights?|jeggings?|joggers?)\b"),
    "dupatta": _R(r"\b(dupp?att?as?|odhnis?|chunnis?)\b"),
    "stole": _R(r"\b(stoles?|shawls?|scarf|scarves|wraps?|mufflers?|vehl)\b"),
    "phulkari": _R(r"\b(phulkari|baghs?(?!\s+(?:print|block)))\b"),   # a shawl only when nothing else is named
    "dress": _R(r"\b(dress(es)?|gowns?|frocks?|jumpsuits?|playsuits?)\b(?!\s?materials?)|\b(maxi|midi)\b(?!\s+skirts?)"),
    "jacket": _R(r"\b(jackets?|shrugs?|overlays?|cover[- ]?ups?|ponchos?|overcoats?|trench\s?coats?|capes?|coats?|waistcoats?|bandi|kimonos?|cardigans?|blazers?)\b"),
    "coord": _R(r"\bco[- ]?c?ords?\b|\bcoords?\b"),
    "piece3": _R(r"\b3\s?-?\s?(pc|pcs|piece)s?\b|\bthree[- ]piece\b"),
    "set": _R(r"\bsets?\b|\bcombos?\b|\b2\s?-?\s?(pc|pcs|piece)s?\b|\btwo[- ]piece\b|\bwith\b|&|\band\b|\+"),
    "night": _R(r"\bnight\s?wear\b|\bnight\s?suits?\b|\bnight(y|ie|ies)\b|\bnight\s?dress(es)?\b|\blounge\s?(sets?|pants?|dress(es)?|co-?ords?)\b|\b(pyjama|pajama)\s?suits?\b|\bpyjamas?\b|\bpajamas?\b|\blounge\s?wear\b|"
                r"\bsleep\s?wear\b|\bnight\s?gowns?\b"),
}
_MULTIPACK = _R(r"\b(set|pack|combo)\s+of\s+\d+\b|\b\d+\s*(pcs?|pieces?)\s+set\b|\bcombo\b")


_PYJAMA_ONLY = re.compile(r"((pyjamas?|pajamas?)\s?)+")


def _only_piece3(g):
    return g["piece3"] and not any(g[k] for k in ("lehenga", "saree", "material", "kurta", "suit", "top", "bottom", "dress",
                                                  "jacket", "coord", "dupatta", "stole"))


def _slip_only(title, ptype):
    """A slip sold on its own (or a pack of slips). "Kurta with Inner Slip" and slip dresses are not."""
    if not _SLIP.search(title) or _G["dress"].search(f"{title} {ptype}"):
        return False
    return not any(_G[k].search(title) for k in ("lehenga", "saree", "material", "kurta", "suit", "bottom", "jacket", "coord", "dupatta"))


_EXTRAS = _R(r"\boptional\s+(plain\s+)?sarees?\b|\b(plain\s+)?sarees?\s+optional\b|"
                     r"\bwith\s+(a\s+)?matching\s+neck\s?pieces?\b")   # extras: "Blouse - Saree Optional" is a blouse, "Raw Silk with Matching Neck Piece" a saree


def _what(text):
    """Category from what the product IS (garment words), or None."""
    if not text:
        return None
    t = _EXTRAS.sub(" ", text)
    if _INNERWEAR.search(t):
        return "Innerwear"
    if _SAREE_ADDON.search(t):
        return "Accessories"
    if _NONSALE.search(t):
        return "Home & gifts"
    g = {k: bool(rx.search(t)) for k, rx in _G.items()}
    m = re.search(r"\bfabrics?\s+for\b", t, re.I)
    if m and not (g["material"] or g["suit"] or g["saree"]) and not any(   # "Kurti in Soft Rayon Fabric for All-Day Comfort" is a kurti
            _G[k].search(t[:m.start()]) for k in ("lehenga", "kurta", "top", "bottom", "dress", "jacket", "coord")):
        return "Fabrics"  # "Silk Fabric for Pyjama, Chudidar, Furnishings"
    if g["night"] and not (_PYJAMA_ONLY.fullmatch(" ".join(m.group(0).lower() for m in _G["night"].finditer(t)))
                           and (g["kurta"] or g["dupatta"] or g["piece3"]
                                or (g["suit"] and not re.search(r"\b(pyjama|pajama)\s?suits?\b", t, re.I)))):
        return "Nightwear & loungewear"  # "Kurta Set with Pyjamas and Dupatta" is a kurta set, not nightwear
    if _only_piece3(g):  # "3 Piece" alone says how many, not what: "Rings (3 Piece)" is jewellery
        for rx, cat in ((_JEWEL_ITEM, "Jewellery"), (_BAGS, "Bags"), (_FOOTWEAR, "Footwear")):
            if rx.search(t):
                return cat
    garment = any(g[k] for k in ("lehenga", "saree", "material", "kurta", "suit", "top", "bottom", "dress", "jacket", "coord", "piece3"))
    if not garment:
        if _FOOD.search(t) and not (g["dupatta"] or g["stole"] or _FOOTWEAR.search(t)):   # "Green Tea Chanderi Dupatta", "Coffee Brown Jutti"  # gifts and food, even with a potli or brooch
            return "Home & gifts"
        if re.search(r"\bbugadi\b", t, re.I):  # "Clip On Bugadi" is ear jewellery, not a hair clip
            return "Jewellery"
        if _ACC_FIRST.search(t):  # "Hair Clip with Scarf", bows, neck warmers, bag charms
            return "Accessories"
        if re.search(r"\bjewell?e?ry\s+(box(es)?|organi[sz]ers?|cases?|stands?)\b", t, re.I):
            return "Home & gifts"
        if _JEWELLERY.search(t) and not ((g["dupatta"] or g["stole"] or g["phulkari"]) and not _JEWEL_ITEM.search(t)):
            return "Jewellery"  # "Fabric & Wood Statement Necklace"; "Banarasi Kundan Dupatta" stays a dupatta
        if _BAGS.search(t):
            return "Bags"
        if _FOOTWEAR.search(t):  # "Phulkari Shoe" is a shoe, not a phulkari shawl
            return "Footwear"
        if g["dupatta"] and re.search(r"\bsets?\s+with\b[^|]*\bdupp?att?as?\b", t, re.I):
            return "Kurta sets"  # "White Chikan Set With Dupatta" is an outfit, not a dupatta
        if g["dupatta"] or g["stole"]:  # "Gift Box of Pashmina Stole" is a stole
            return "Dupattas"
        if re.search(r"\bpavadai\b", t, re.I):
            return "Lehengas"
        if _HOME.search(t):  # before Fabrics: "Kalamkari Fabric Cover Notebook"; before phulkari: "Bagh Print Bedsheet"
            return "Home & gifts"
        if re.search(r"\bneck\s?ties?\b|\bcuff\s?links?\b", t, re.I):
            return "Accessories"
        if _FABRIC.search(t):
            return "Fabrics"
        if g["phulkari"]:
            return "Dupattas"
        if _FOOTWEAR.search(t):
            return "Footwear"
        if _JEWELLERY.search(t):
            return "Jewellery"
        if _BAG_ETC.search(t):
            return "Accessories"
        return None
    if g["lehenga"]:
        return "Fabrics" if re.search(r"\bfabrics?\W*$", t, re.I) else "Lehengas"   # "Lahenga Pattern Katan Silk Fabric"
    if g["saree"]:
        # "Saree Blouse" / "Saree Blouse Piece" with no saree in the deal = a blouse
        rest = re.sub(r"\b(sarees?|saris?)\s+blouses?\b|\bfor\b[^|.]{0,40}?\b(sarees?|saris?)\b", " blouse ", t, flags=re.I)
        rest = rest if re.search(r"\bblouses?\b", t, re.I) else t
        if g["top"] and not _G["saree"].search(rest):
            return "Tops & shirts"
        return "Sarees"
    if re.search(r"\bblouse\s+(piece|material|fabric)s?\b|\bun-?stitch\w*\s+blouses?\b", t, re.I) and not (
            g["kurta"] or g["suit"] or g["bottom"] or g["dress"] or g["jacket"] or g["dupatta"] or g["coord"]):
        # cloth for a blouse goes with Fabrics (Garima, 25 Dec); "Organza Silk with Unstitched Blouse Piece" is a saree
        return "Sarees" if re.search(r"\bwith\b[^|]*\bblouse\b", t, re.I) else "Fabrics"
    if g["material"]:
        if re.search(r"\b(brocade|kurt[ai])\s+fabrics?\b", t, re.I) and not (g["suit"] or g["dupatta"] or g["piece3"]):
            return "Fabrics"  # loose cloth: "Brocade Fabric ... Unstitched Dress Material", "Unstitched Kurti Fabric"
        return "Kurta sets"
    if g["kurta"]:
        if g["bottom"] or g["dupatta"] or g["suit"] or g["piece3"] or g["coord"] or re.search(r"\bsets?\b|\b(pyjama|pajama)s?\b", t, re.I):
            return "Kurta sets"
        return "Kurtas"
    if g["suit"] and not g["jacket"]:
        return "Kurta sets"
    if g["coord"] or g["piece3"] or (g["top"] and g["bottom"]):
        # a 3-piece or any set with a dupatta is an Indian suit set
        return "Kurta sets" if (g["dupatta"] or g["piece3"]) else "Co-ord sets"
    if g["dress"]:
        return "Dresses"
    if g["jacket"]:  # "Cape Set" = a whole outfit
        return "Co-ord sets" if re.search(r"\bsets?\b", t, re.I) else "Jackets & overlays"
    if g["top"]:
        return "Tops & shirts"
    if g["bottom"]:
        # "Palazzo Set", "Sharara Set", "Pant Set" = a whole outfit; "Pack of 2 leggings" = bottoms
        if re.search(r"\bsets?\b", t, re.I) and re.search(r"\b(salwar|sharara|gharara|farshi|farsi|patiala)\b", t, re.I):
            return "Kurta sets"
        if re.search(r"\bsets?\b", t, re.I) and not _MULTIPACK.search(t):
            return "Kurta sets" if re.search(r"\b(salwar|sharara|gharara|farshi|farsi|churidars?|patiala)\b", t, re.I) or g["dupatta"] else "Co-ord sets"
        if re.search(r"\b(salwar|sharara|gharara)\b", t, re.I) and (
                g["dupatta"] or re.search(r"\b(tops?|choli|blouse|tunic|kurti|yoke|bottom|neck|neckline|v-neck|sleeves?|material|unstitched)\b", t, re.I)):
            return "Kurta sets"  # "Sharara with Dupatta"; not "Sharara With Pleats" (25 Dec)
        return "Skirts" if re.search(r"\b(skirts?|sarongs?)\b", t, re.I) else "Pants"
    return None


_CATEGORY_OVERRIDES = None


def category_override(url):
    global _CATEGORY_OVERRIDES
    if _CATEGORY_OVERRIDES is None:
        try:
            with open("data/category_overrides.json", encoding="utf-8") as fh:
                _CATEGORY_OVERRIDES = {k: v for k, v in json.load(fh).items() if not k.startswith("_")}
        except (OSError, ValueError):
            _CATEGORY_OVERRIDES = {}
    return _CATEGORY_OVERRIDES.get(url or "")


def classify(title, product_type="", tags="", hint=None, sizes=""):
    """Return one of CATEGORIES for a product."""
    head = f"{title} {product_type}"
    if _BABY_CARE.search(head) or not_a_product(title, product_type):
        return "Home & gifts"
    if _SERVICE_TYPE.search(product_type or ""):
        return "Home & gifts"
    # blocks first, from title + the brand's own product type (tags are often noisy)
    style_name = adult_sized(sizes) and not _KIDS_SURE.search(head)
    if _KIDS_WORD.search(head) and not style_name:
        return "Kidswear"
    if _MEN_WORD.search(head) and not re.search(r"\bsar(ee|i)s?\b", title or "", re.I):
        return "Menswear"
    if _MEN_GARMENT.search(_no_name_words(head)) and not _WOMENS_GARMENT.search(title or ""):
        return "Menswear"
    if (_BABY.search(head) or _BABY_TYPE.search(product_type or "")) and not style_name:
        return "Kidswear"
    if _INNERWEAR.search(head) or _BRALETTE_TYPE.search(product_type or ""):
        return "Innerwear"
    if _slip_only(title or "", product_type or ""):
        return "Innerwear"
    if hint:
        w = _what(title)
        if (w == "Kurta sets" and hint == "Co-ord sets") or (hint == "Pants" and w == "Skirts"):
            return w
        return hint
    if re.search(r"\b(night|sleep)\s?wear\b|\bnight\s?suits?\b", product_type or "", re.I) and not _G["kurta"].search(title or ""):
        return "Nightwear & loungewear"  # "Silk Shorts With Camisole Set", type Nightwear
    # what the title says it is; then the brand's product type; tags last
    if _only_piece3({k: bool(rx.search(title or "")) for k, rx in _G.items()}):
        cat = _what(product_type)  # "Floral Three Piece Set": the brand's type knows better ("Readymade Suits", "Necklace")
        if cat:
            return cat
    for text in (title, product_type, " ".join(re.findall(r"(?i)filterclass_([^|]+)", tags or "")) or tags):
        cat = _what(text)
        if cat:
            return cat
    return "Other"


FIELDS = ["source", "category", "gender", "product_type", "product_id", "title", "brand", "url",
          "price", "mrp", "discount_pct", "sizes_available", "sizes_all", "sizes_num", "bangle_sizes",
          "colour", "colour_raw", "in_stock", "image", "tags", "desc_attrs", "published_at", "scraped_at"]


# ---------------------------------------------------------------------------
# Size normalisation: "S (36)", "S - 36", "SMALL", "36" -> "S".
# "Set of 3", "Unstitched", kids' ages etc. are not sizes and are dropped.
# ---------------------------------------------------------------------------
SIZE_ORDER = ["XXS", "XS", "S", "M", "L", "XL", "XXL", "3XL", "4XL", "5XL", "6XL", "7XL", "8XL", "Free size"]
_BUST = {30: "XXS", 32: "XXS", 34: "XS", 36: "S", 38: "M", 40: "L", 42: "XL", 44: "XXL",
         46: "3XL", 48: "4XL", 50: "5XL", 52: "6XL", 54: "7XL", 56: "8XL"}


def normalise_size(raw):
    t = re.sub(r"[^A-Z0-9]+", " ", str(raw).upper()).strip()
    if not t:
        return None
    if re.search(r"\bFREE\b|\bONE SIZE\b|\bFS\b|\bFREESIZE\b", t):
        return "Free size"
    if re.search(r"\bSET\b|STITCH|\bYRS?\b|\bYEARS?\b|\bMONTHS?\b|\bKIDS?\b", t):
        return None
    m = re.search(r"\b([2-8])\s?XL\b", t)
    if m:
        return "XXL" if m.group(1) == "2" else m.group(1) + "XL"
    m = re.search(r"\b(X{3,8})L\b", t)
    if m:
        return f"{len(m.group(1))}XL"
    for pat, size in [(r"\bXXL\b|\bXX L\b|\bDOUBLE XL\b", "XXL"), (r"\bXL\b|\bEXTRA LARGE\b|\bX LARGE\b", "XL"),
                      (r"\bXXS\b", "XXS"), (r"\bXS\b|\bEXTRA SMALL\b|\bX SMALL\b", "XS"),
                      (r"\bS\b|\bSMALL\b", "S"), (r"\bM\b|\bMEDIUM\b", "M"), (r"\bL\b|\bLARGE\b", "L")]:
        if re.search(pat, t):
            return size
    m = re.search(r"\b(\d{2})\b", t)
    if m and int(m.group(1)) in _BUST:
        return _BUST[int(m.group(1))]
    return None


def bangle_sizes(values):
    """Bangle sizes as brands write them ("2.4", "2-6", "2/8", "Size 2.10") -> "2.4" ...; kept apart from clothing sizes."""
    out = []
    for v in values:
        m = re.search(r"\b2\s?[.\-/]\s?(2|4|6|8|10|12)\b", str(v))
        z = m and f"2.{m.group(1)}"
        if z and z not in out:
            out.append(z)
    return out


def normalise_sizes(values):
    out = []
    for v in values:
        z = normalise_size(v)
        if z and z not in out:
            out.append(z)
    return sorted(out, key=SIZE_ORDER.index)


SHOE_SIZES = [f"EU {n}" for n in range(33, 49)] + [f"UK {n}" for n in range(1, 14)]
WAIST_SIZES = [str(n) for n in range(26, 51)]


def number_sizes(values):
    """Sizes given as plain numbers ("38", "EU 39", "UK-6", "32"): kept as written, because 38 is a bust, a shoe or a waist
    depending on the product. Used for Shoe size and men's Waist (product_attrs)."""
    out = []
    for v in values:
        if re.search(r"\d\s*(Y|YRS?|YEARS?|M|MONTHS?)\b", str(v).upper()):
            continue  # a child's age
        for sys_, n in re.findall(r"\b(EU|EURO?|UK|IND?|INDIA)?[\s\-:/]*(?<![\d.])(\d{1,2})(?![\d.]|\s*(?:CM|XL))", str(v).upper()):
            z = ("UK " if sys_[:1] in ("U", "I") else "EU " if sys_ else "") + n
            if z not in out:
                out.append(z)
    return out


def shoe_sizes(nums):
    """"38" -> EU 38, "6" -> UK 6 (Indian and UK shoe sizes are the same)."""
    got = {z if " " in z else (f"EU {z}" if int(z) >= 33 else f"UK {z}") for z in nums}
    return [z for z in SHOE_SIZES if z in got]


def is_size_option(name):
    return "size" in name


def is_colour_option(name):
    return "colo" in name  # color / colour / Select Colour ...


# ---------------------------------------------------------------------------
# Colour normalisation: every brand's colour words -> one short list.
# Edit COLOUR_WORDS to add new words you see in the data.
# ---------------------------------------------------------------------------
COLOUR_WORDS = {
    "Black": ["black", "charcoal", "jet"],
    "White": ["white", "off-white", "off white", "ivory", "pearl"],
    "Beige": ["beige", "cream", "ecru", "nude", "sand", "khaki", "tan", "camel", "fawn"],
    "Brown": ["brown", "walnut", "coffee", "chocolate", "mocha", "rust", "copper"],
    "Red": ["red", "scarlet", "cherry", "crimson", "tomato"],
    "Maroon": ["maroon", "wine", "burgundy", "oxblood"],
    "Pink": ["pink", "rani", "rose", "blush", "coral", "fuchsia", "magenta", "salmon"],
    "Orange": ["orange", "peach", "tangerine", "apricot"],
    "Yellow": ["yellow", "mustard", "lemon", "haldi", "ochre"],
    "Green": ["green", "sage", "mint", "olive", "jade", "emerald", "pista",
              "pistachio", "mehendi", "lime", "bottle green"],
    "Blue": ["blue", "navy", "indigo", "aqua", "turquoise", "teal", "sky",
             "cobalt", "denim", "firozi", "jade blue"],
    "Purple": ["purple", "lavender", "lilac", "jamuni", "violet", "mauve",
               "plum", "grape", "grapewine", "orchid", "onion"],
    "Grey": ["grey", "gray", "silver", "ash", "steel"],
    "Gold": ["gold", "golden"],
    "Multicolour": ["multicolor", "multicolour", "multi-color", "multi colour",
                    "multi-colour", "multi color", "multi"],
}
# "onion pink" should be Pink, not Purple: longer phrases win at the same spot
COLOUR_WORDS["Pink"] += ["onion pink", "dusty pink", "hot pink", "baby pink"]
_COLOUR_PATTERNS = sorted(
    ((w, c) for c, ws in COLOUR_WORDS.items() for w in ws),
    key=lambda x: -len(x[0]))


def normalise_colour(text):
    """Return the canonical colour for the earliest colour word in text."""
    if not text:
        return ""
    t = text.lower()
    best = None  # (start, -len, colour)
    for word, colour in _COLOUR_PATTERNS:
        for m in re.finditer(r"(?<![a-z])" + re.escape(word) + r"(?![a-z])", t):
            cand = (m.start(), -len(word), colour)
            if best is None or cand < best:
                best = cand
    return best[2] if best else ""


def colour_for(raw_option, title):
    return normalise_colour(raw_option) or normalise_colour(title) or "Other"


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------
class Fetcher:
    def __init__(self):
        self.s = requests.Session()
        self.s.headers["User-Agent"] = USER_AGENT
        self.robots = {}
        self.last = 0.0

    def allowed(self, url):
        p = urlparse(url)
        root = f"{p.scheme}://{p.netloc}"
        if root not in self.robots:
            rp = robotparser.RobotFileParser()
            try:
                r = self.s.get(root + "/robots.txt", timeout=TIMEOUT)
                rp.parse(r.text.splitlines() if r.ok else [])
            except requests.RequestException:
                rp.parse([])
            self.robots[root] = rp
        return self.robots[root].can_fetch(USER_AGENT, url)

    def get(self, url, **kw):
        if not self.allowed(url):
            raise PermissionError(f"robots.txt disallows {url}")
        wait = DELAY_SEC - (time.time() - self.last)
        if wait > 0:
            time.sleep(wait)
        for attempt in range(3):
            try:
                r = self.s.get(url, timeout=TIMEOUT, **kw)
                self.last = time.time()
                if r.status_code == 429:
                    time.sleep(10 * (attempt + 1))
                    continue
                r.raise_for_status()
                return r
            except requests.RequestException as e:
                code = getattr(getattr(e, "response", None), "status_code", None)
                if attempt == 2 or (code and 400 <= code < 500):
                    raise  # "not found" / "forbidden" won't change on a retry
                print(f"  retry {attempt + 1} for {url}: {e}", file=sys.stderr)
                time.sleep(3 * (attempt + 1))
        raise RuntimeError(f"failed: {url}")


# ---------------------------------------------------------------------------
# Indian-wear attributes: work, print, fabric, shape, bottom, dupatta,
# neckline, sleeves, occasion, stitching. Matched from product text.
# ---------------------------------------------------------------------------
# group -> list of (value, regex). Order inside a group = display order.
ATTR_RULES = {
    "work": [
        ("Chikankari", r"chikan\w*|lucknowi"),
        ("Gota patti", r"gota|gotta"),
        ("Zari & zardozi", r"zari|zardo[sz]i|zardozi|dabka|dabaka|tilla|marodi|kasab"),
        ("Mirror work", r"mirror|sheesha|shisha|abla"),
        ("Sequins", r"sequin\w*|sequen\w*|sitara|mukaish|mukesh|badla"),
        ("Thread & resham", r"thread\s?work|resham|aari|kashidakari|kashida|kantha|phulkari|kutch\w* work|sozni|parsi|cross[- ]?stitch"),
        ("Beads & pearls", r"bead\w*|pearl\w*|moti\b|stone\s?work|cut\s?dana|cutdana|kundan|crystal\w*"),
        ("Lace & trims", r"lace\w*|tassel\w*|piping|pompom|pom[- ]pom|fringe"),
        ("Pintucks & pleats", r"pin\s?tuck\w*|pleat\w*|smock\w*|shirr\w*"),
        ("Cutwork & applique", r"cut\s?work|applique|appliqu\w*|patch\s?work|schiffli|eyelet|hakoba"),
        ("Embroidered & embellished", r"embroider\w*|embelli\w*|handwork|hand\s?work|work(?:ed)?\s+(?:kurta|set|suit)"),
    ],
    "print": [
        ("Hand block print", r"hand[- ]?block|block[- ]?print\w*|blockprint\w*|sanganeri|bagru|dabu|daboo|indigo dabu|kalamkari|kalmkari"),
        ("Ajrakh", r"ajrakh|ajrak"),
        ("Bandhani & leheriya", r"bandhan[ie]|bandhej|bandej|lehe?riya|leheria"),
        ("Tie-dye & shibori", r"tie[- ]?(?:and[- ])?dye|tie[- ]dyed|shibori|clamp[- ]dye"),
        ("Ikat", r"ikat|ikkat|pochampally|patola"),
        ("Hand painted", r"hand[- ]?paint\w*|pichwai|madhubani"),
        ("Woven & jacquard", r"woven|jacquard|jaquard|brocade|banaras\w*|benaras\w*|jamdani|kota\s?doria|zari\s?woven"),
        ("Floral", r"floral\w*|flower\w*|bloom\w*|botanical|roses|lotus"),
        ("Paisley", r"paisley|buta|butti|booti|keri|kairi"),
        ("Geometric & abstract", r"geometric|abstract|chevron|polka|dots?\b|dotted"),
        ("Stripes & checks", r"stripe\w*|striped|check\w*|plaid|gingham|houndstooth"),
        ("Motifs & animals", r"animal|bird\w*|elephant|parrot|leopard|motif\w*|ethnic motif"),
        ("Solid", r"\bsolid\b|\bplain\b"),
        ("Printed", r"print\w*"),
    ],
    "fabric": [  # base fabric only; weaves (Banarasi, Chanderi, Maheshwari, Kanjivaram...) are in Craft (25 Dec)
        ("Silk", r"(?<!art\s)(?<!art-)(?<!semi\s)(?<!semi-)(?<!faux\s)(?<!poly\s)(?<!cotton\s)(?<!cotton-)silk|katan|mulberry|kora\b|pure\s?zari"),
        ("Cotton silk", r"cotton[\s-]?silk|silk[\s-]?cotton|kota\b|kota\s?doria|chanderi\s?cotton"),
        ("Art silk & semi silk", r"art[\s-]?silk|semi[\s-]?silk|faux\s?silk|poly[\s-]?silk|silk\s?blend|dola\s?silk|vichitra"),
        ("Cotton", r"(?<!silk\s)(?<!silk-)cotton(?![\s-]?silk)|mul\s?mul|mal\s?mal|khadi|cambric|poplin|voile|lawn\b|handloom\s?cotton"),
        ("Linen", r"linen"),
        ("Georgette", r"georgette|gorgette"),
        ("Chiffon", r"chiffon|chinon"),
        ("Organza", r"organza|organdy"),
        ("Crepe", r"crepe|crape"),
        ("Rayon & viscose", r"rayon|viscose|liva\b|lyocell|tencel"),
        ("Modal", r"modal"),
        ("Muslin", r"muslin"),
        ("Satin", r"satin|charmeuse|shantoon|shantung"),
        ("Velvet", r"velvet|velour"),
        ("Net & tulle", r"\bnet\b|tulle|mesh"),
        ("Tissue", r"tissue"),
        ("Tussar", r"tussar|tussah|tussore"),
        ("Wool & pashmina", r"wool|woollen|pashmina|cashmere|merino|angora"),
        ("Denim", r"denim"),
        ("Polyester & blends", r"polyester|poly\s?blend|lycra|spandex|nylon"),
    ],
    "silhouette": [
        ("Anarkali", r"anarkali|anarakali|kalidar|kalidaar|kalis?\b|panelled|paneled|panel\b"),
        ("A-line", r"a[- ]?line|aline"),
        ("Straight", r"straight"),
        ("Angrakha", r"angrakha|angarkha|wrap|overlap"),
        ("Kaftan & choga", r"kaftan|caftan|choga|chauga"),
        ("Flared", r"flare\w*|flair\w*|umbrella|ghera|gher"),
        ("Peplum", r"peplum"),
        ("Short kurti", r"short\s?kurt\w*|kurti\s?top|tunic"),
        ("Asymmetric & high-low", r"asymmetr\w*|high[- ]low|hi[- ]lo"),
        ("Tiered", r"tier\w*"),
        ("Empire & gathered", r"empire|gather\w*"),
        ("Pathani", r"pathani"),
        ("Jacket & layered", r"jacket|shrug|cape\b|layered"),
    ],
    "bottom": [
        ("Palazzo", r"pal+az+o\w*|palaz+o|pallazo"),
        ("Sharara", r"sharara"),
        ("Gharara", r"gharara|garara"),
        ("Farshi salwar", r"farshi"),
        ("Salwar & patiala", r"salwar|shalwar|patiala|dhoti\s?salwar|afghani"),
        ("Churidar", r"churidar|churidaar|leggings?"),
        ("Dhoti", r"dhoti"),
        ("Skirt", r"skirt|lehenga|ghagra|ghaghra"),
        ("Pants & trousers", r"pant\w*|trouser\w*|cigarette|straight\s?bottom|bottoms?\b"),
    ],
    "dupatta": [
        ("With dupatta", r"dupatta|dupata|duppatta|stole|odhni|\b3\s?-?\s?(?:pc|pcs|piece)s?\b|three[- ]piece"),
    ],
    "neck": [
        ("V-neck", r"v[- ]?neck"),
        ("Round neck", r"round\s?neck"),
        ("Collar & mandarin", r"collar\w*|mandarin|band\s?neck|chinese\s?neck"),
        ("Sweetheart", r"sweetheart"),
        ("Square neck", r"square\s?neck"),
        ("Boat neck", r"boat\s?neck|bateau"),
        ("Keyhole & notch", r"key\s?hole|notch\w*|placket"),
        ("Halter & off-shoulder", r"halter|off[- ]?shoulder|strap\w*|spaghetti"),
        ("U-neck & scoop", r"u[- ]?neck|scoop"),
    ],
    "sleeve": [
        ("Sleeveless", r"sleeveless|sleeve\s?less|strappy"),
        ("Half & short sleeves", r"(?:short|half|cap|elbow)[\s-]?(?:length\s)?sleeve\w*|sleeves?(?:\s(?:length|type|style))?\s?[:\-–]\s?(?:short|half|cap|elbow)"),
        ("3/4 (quarter) sleeves", r"3\s?/\s?4|three[\s-]*(?:quarter|fourth)|quarter[\s-]?sleeve\w*"),
        ("Full sleeves", r"(?:full|long)[\s-]?(?:length\s)?sleeve\w*|sleeves?(?:\s(?:length|type|style))?\s?[:\-–]\s?(?:full|long)"),
        ("Bell & flared sleeves", r"bell\s?sleeve\w*|flared\s?sleeve\w*|bell\b"),
        ("Puff sleeves", r"puff\w*\s?sleeve\w*|puff\b|bishop|balloon"),
    ],
    "occasion": [
        ("Wedding & bridal", r"wedding|bridal|bride\w*|trousseau|sangeet|haldi|mehendi|mehndi|cocktail"),
        ("Festive", r"festive|festival|diwali|eid|puja|pooja|navratri|garba|rakhi|karwa|teej|onam|pongal|celebration"),
        ("Party", r"\bparty\b|evening|occasion"),
        ("Office", r"office|work\s?wear|workwear|formal"),
        ("Casual & daily", r"casual|daily|everyday|lounge|comfort|summer essential|basics?"),
    ],
    "stitch": [  # "Ready to wear" is also the default for stitched garments, see product_attrs
        ("Ready to wear", r"ready[\s-]to[\s-]wear|pre[\s-]?stitch\w*|pre[\s-]?draped|(?<!un)(?<!un-)(?<!semi-)(?<!semi )stitched\s+(?:suit|kurta|salwar|dress)"),
        ("Semi-stitched", r"semi[\s-]?(?:un)?stitch\w*"),
        ("Unstitched", r"(?<!semi\s)(?<!semi-)un[\s-]?stitch\w*(?!\s+blouse)|dress\s?material|suit\s?material|salwar\s?material|ready\s?to\s?stitch|fabric\s?set"),
        ("Made to measure", r"made[\s-]to[\s-]measure|bespoke|custom[\s-]?(?:size|fit|stitch|made|tailor)\w*|customi[sz]ed\s+(?:size|fit|stitch)\w*|your\s+measurements"),
        ("Customisable", r"customi[sz]able|customi[sz]ations?|can\s+be\s+customi[sz]ed"),
    ],
}
COMPILED = None  # built after ATTR_RULES is complete (below)

# Jewellery & accessories filters (Garima's QA sheet, Filters tab rows 1036+, 23 Nov)
ATTR_RULES.update({
    "jtype": [  # order matters: first match wins ("Necklace Set" is a set)
        ("Nose pins & naths", r"nose[\s-]?(?:pins?|rings?|studs?|clips?)|naths?\b|nathnis?|septum"),
        ("Jewellery sets", r"(?:jewell?e?ry|necklaces?|chokers?|earr?ings?|bridal|kundan|polki|pendant|mala|haar|temple)\s+(?:gift\s+)?sets?|pitaara|"
                            r"(?:necklaces?|chokers?|pendants?|mala|haar)\s+(?:with|&|and|\+)\s+(?:\w+\s+)?(?:earr?ings?|jhumk[ai]s?|studs?)|\bcombos?\b"),
        ("Earrings", r"earr?ings?|jh?umk[ai]s?(?!.*neck)|studs?\b|chand\s?bal\w*|dangl(?:er)?s?\b|dangles?\b|hoops?\b|bugadi|ear\s?cuffs?|\bbalis?\b|drops\b|sui\s?dhaga"),
        ("Necklaces", r"necklaces?|kaintha|neck\s?pieces?|chokers?|\bmala\b|\bhaa?ra?m?\b|pend[ae]nts?|lariats?|mangalsutras?|hasli|chains?\b"),
        ("Rings", r"(?<!nose\s)rings?\b"),
        ("Headpieces", r"maang|mang\s?tikka|tikkas?|matha\s?patti|passa|jhoomar|head\s?pieces?|borla|sheesh\s?(?:phool|patti)|hair\s?pins?|head\s?bands?|juda\b|jada\b|billais?|gajras?|tiaras?|mang\s?tikk?as?|pasa\b"),
        ("Ear chains (maatal)", r"maa?tt?als?|(?:ear|kaan)\s?chains?"),
        ("Watches", r"watch(?:es)?"),
        ("Brooches", r"brooch(?:es)?"),
        ("Kamar bandh", r"kamar\s?bandh?|kamarband|waist\s?(belts?|chains?)|kardhani|tagdi"),
        ("Haath phool", r"ha+th\s?ph?ool|hathphool|hand\s?harness"),
        ("Anklets", r"anklets?|payals?|pajeb"),
        ("Bracelets", r"bracelets?|wedding\s+ga+n+a|cuffs?\b"),
        ("Bangles", r"bangles?|kadas?\b|karas?\b|chudi|choodi"),
        ("Charms & beads", r"charms?|ceramic\s+beads?"),
    ],
    "metal": [  # base metal, as the brand names it (title / type, then the description)
        ("Silver (925 / sterling)", r"925|sterling|pure\s?silver|silver\s?925"),
        ("German silver", r"german\s?silver"),
        ("Brass", r"brass"),
        ("Copper", r"copper"),
        ("Alloy / metal", r"alloy|base\s?metal|white\s?metal|zinc"),
        ("Oxidised (metal not named)", r"oxidi[sz]ed"),
    ],
    "earring": [
        ("Bugadi", r"bugadi"),
        ("Chandbalis", r"chand\s?bal\w*"),
        ("Chandelier", r"chandelier"),
        ("Cluster", r"cluster"),
    ],
    "bangle_size": [(z, re.escape(z) + r"(?!\d)") for z in ("2.2", "2.4", "2.6", "2.8", "2.10", "2.12")],
    "atype": [  # first match wins
        ("Ties & bow ties", r"neck[\s-]?ties?|ascots?|cravats?|(?<!hair\s)(?<!side\s)(?<!waist\s)ties?\b(?!\s*-?\s*(?:up|dye|&|and\s+dye))"),
        ("Pocket squares", r"pocket[\s-]?squares?"),
        ("Cufflinks & buttons", r"cuff\s?links?|kurta\s+buttons?|buttons?\s+sets?|sherwani\s+buttons?"),
        ("Turbans & safas", r"turbans?(?!\s?(?:bands?|pins?|needles?))|pagris?|pagdis?|safas?|dastars?|patkas?|parnas?|dumall?as?|topis?|baaj|salai|thatha|fift(?:y|iyan)|malmal\s+f74"),
        ("Kalgi & sehra", r"kalgis?|sehras?"),
        ("Card & passport holders", r"(?:card|passport)\s?holders?"),
        ("Phone cords & straps", r"phone\s?(?:cords?|straps?|&)|bead(?:ed)?\s?cords?|threadwrapped\s?cords?|cords?\b"),
        ("Kaleeras", r"kalee?ra\w*|kali?ra\w*"),
        ("Bindis", r"bindis?"),
        ("Gift sets", r"(?:gift\s+)?sets?\s+for\s+(?:him|men)|gift\s+sets?"),
        ("Hair accessories", r"hair|kangh?as?\b|scrunchies?|srunchies?|scranchies?|clips?\b|bows?\b|bun\s?sticks?|claws?\b|head\s?bands?|parandi|paranda|gajras?|juda|tic\s?tac"),
        ("Belts", r"belts?\b|beltt|kamarbandh|hip\s?chains?|waist\s?chains?"),
        ("Caps & hats", r"caps?\b|hats?\b|visors?|berets?|beanies?"),
        ("Sunglasses", r"sunglass\w*|(?:aviator|polygonal|rectangular|oval|round|cat[- ]?eye)\s+(?:sun)?glasses"),
        ("Spectacle chains & lanyards", r"(?:spec|spectacle|chashma|eyewear)\s?(?:chains?|lanyards?|dori|cords?)|lanyards?|chashma\s?dori"),
        ("Spectacle cases & pouches", r"specs?\s?wraps?|spectacle|specta\s?case|chashma|eyewear|spec\s?(?:case|pouch)"),
        ("Bag charms", r"bag\s?charms?|charms?"),
        ("Keychains", r"key\s?(chains?|rings?)|keychains?|keyrings?"),
        ("Socks & stockings", r"socks|stockings?|panty\s?ho\w*|leg\s?warmers?"),
        ("Gloves", r"gloves|mittens"),
        ("Neck warmers", r"neck\s?warmers?"),
        ("Saree add-ons", r"sarees?\s+(falls?|pins?|brooch(es)?|belts?|covers?)|falls?\s+for\s+sarees?|tassels?|latkans?"),
        ("Brooches & lapel pins", r"brooch(es)?|pins?\b"),
        ("Masks", r"masks?"),
        ("Umbrellas", r"umbrellas?"),
    ],
    # second level, shown once the Type above is picked (gated in product_attrs)
    "hair": [  # first match wins: "Rubber Band/Scrunchie" is a scrunchie
        ("Scrunchies", r"scrunchies?"),
        ("Rubber bands & ties", r"rubber\s?bands?|hair\s?ties?|elastics?|pony\s?tail\s?holders?"),
        ("Claw clips", r"claws?|hair\s?clutch\w*"),
        ("Hair clips", r"clips?|barrettes?|tic\s?tac|snap\s?clips?|alligator"),
        ("Hairbands & headbands", r"hair\s?bands?|hairbands?|head\s?bands?|headbands?|alice\s?bands?|tiaras?|turban\s?bands?"),
        ("Bows", r"bows?"),
        ("Hair pins & bun sticks", r"pins?|brooch\w*|bun\s?sticks?|hair\s?sticks?|juda|hair\s?forks?|chopsticks?"),
        ("Gajras & hair flowers", r"gajras?|veni|mogra|hair\s?flowers?|floral\s?buns?"),
        ("Parandis", r"parand\w*"),
        ("Hair jewellery & chains", r"jadai|choti|hair\s?chains?|hair\s?jewell?e?ry|jada\s?billa"),
    ],
    "belt": [
        ("Hip & waist chains", r"hip\s?chains?|waist\s?chains?|chain\s?belts?|chains?|kamarbandh?"),
        ("Jewelled & embellished", r"jewel\w*|kemp|stones?|cz\b|pearls?|beads?|beaded|embellish\w*|zardo[sz]i|mirror|kundan|antique|statement|emblem|brooch|sequin\w*|crystal\w*|rivets?|studded"),
        ("Leather", r"leather|faux"),
        ("Metal & buckle", r"buckle|metal|gold|silver|embossed|chique"),
        ("Fabric & handwoven", r"silk|banarasi|handwoven|fabric|mashru|habutai|embroider\w*|cotton|obi|corset|tie[- ]?up|brocade|velvet|linen"),
    ],
    "hat": [
        ("Berets", r"berets?"),
        ("Shower caps", r"shower"),
        ("Party hats & fascinators", r"fascinators?|feather\w*|embellish\w*|sequin\w*|party"),
        ("Sun & straw hats", r"bucket|floppy|straw|seagrass|panama|sun\s?hats?|fedoras?|visors?|bell\s?hats?|tuft|boater|safari|pork\s?pie|marina|mirage|ruffle"),
        ("Beanies & knit caps", r"beanies?|knit\w*|wool\w*|fur\b|merino|winter|acrylic"),
        ("Caps", r"caps?"),
    ],
})
_SUB_OF = {"hair": "Hair accessories", "belt": "Belts", "hat": "Caps & hats"}  # sub-group -> the Type it belongs to
ATTR_RULES["ntype"] = [  # Nightwear & loungewear: one type per product, first match wins (25 Dec)
    ("Night suits & pyjama sets", r"night\s?suits?|(pyjama|pajama)\s?(sets?|suits?)|sleep\s?sets?|night\s?sets?|shirt\s?(and|&|with)\s?(pyjama|pajama|shorts)"),
    ("Lounge co-ords", r"lounge\s?(sets?|co-?ords?)|co-?ords?|\bsets?\b"),
    ("Nighties & night dresses", r"night(y|ie|ies)\b|night\s?dress(es)?|night\s?gowns?|sleep\s?dress|slip\s?dress"),
    ("Kaftans", r"kaftans?|caftans?"),
    ("Boxers", r"boxers?"),
    ("Pyjamas & lounge pants", r"cargos?|churidaa?rs?|pyjamas?|pajamas?|lounge\s?pants?|joggers?|shorts|track\s?pants?|bottoms?"),
    ("Robes", r"robes?|kimono"),
    ("Nightwear & loungewear sets", r"(?:night|lounge|sleep)\s?wear\s+(?:combos?|sets?)|combos?"),
    ("Lounge tops & tees", r"polos?|tees?\b|t-?shirts?|tops?\b|shirts?\b|camisoles?"),
]
ATTR_RULES["otype"] = [  # Other: one type per product, first match wins (Garima, 28 Dec: show all home goods in Other, with a Type filter)
    ("Swimwear", r"swim\s?(?:wear|suits?)|bikinis?|beach\s?wear"),
    ("Activewear", r"active\s?wear|sports?\s?wear|gym\s?wear|yoga\s?(?:wear|pants?|sets?)|track\s?suits?"),
    ("Rakhis", r"rakhis?|lumbas?\b"),
    ("Bed linen", r"diwan\s+sets?|bed\s?(?:covers?|sheets?|spreads?|linens?|runners?|sets?|throws?|ding)|bedsheets?|quilts?\b|dohars?|razais?|blankets?|comforters?|duvets?|throws?\b(?!\s+(?:pillow|cushion))|coverlets?"),
    ("Cushions & pillows", r"cush?ions?|pillows?|bolsters?|shams?\b|pouff?e?s?\b"),
    ("Curtains", r"curtains?|blinds\b"),
    ("Table linen", r"table\s?(?:covers?|runners?|cloths?|linens?|mats?|napkins?)|(?:farsi\s+)?runners?\b|napkins?|place\s?mats?|tea\s?towels?"),
    ("Towels & bath", r"towels?|bath\s?(?:mats?|robes?|linens?|sets?)|soap\s?(?:dish(?:es)?|dispensers?|holders?)|bathroom|gamchh?as?"),
    ("Rugs & mats", r"rugs?\b|dhurr?ies?|durries?|dari\b|carpets?|namdas?|door\s?mats?|(?:floor|yoga|prayer)\s?mats?|mats?\b"),
    ("Pooja & idols", r"pooja|puja|diyas?|idols?|aarti|chowkis?|kalash|kumkum|deities|urlis?"),
    ("Candles & fragrance", r"burners?|room\s?(?:sprays?|freshn?e?r?s?)|(?:oil|fragrance)?\s?vials?\b|essential\s+oils?|t-?\s?lites?|wax\b(?!\s+batik)|incense|agarbatt?is?|dhoop|fragran\w+|scented|sachets?|potpourri|candles?|tea\s?lights?|votives?|diffusers?|oil\s+warmers?"),
    ("Lamps & lights", r"lamps?\b|lamp\s?shades?|lanterns?|lighting|string\s+lights?|chandeliers?|sconces?"),
    ("Stationery & books", r"note\s?books?|book\s?ends?|(?:daily|sticky)\s+notes?|note\s?pads?|diar(?:y|ies)|journals?|planners?|stationery|pens?\b|pencils?|(?:greeting|post|playing|note)\s?cards?|book\s?marks?|calendars?|books?\b|sketch\s?books?|"
                           r"envelopes?|stickers?|gift\s?tags?|wrapping\s+paper|paper\s?weights?|desk\s+organi[sz]ers?"),
    ("Toys & games", r"toys?\b|dolls?\b|puzzles?|games?\b|rattles?|board\s?games?|ludo|teethers?|baby\s?mobiles?"),
    ("Kitchen & dining", r"mugs?\b|cups?\b|kulha[dr]s?|plates?\b|bowls?|trays?\b|(?:tea|coffee)\s?(?:sets?|pots?|cos(?:y|ies)|&\s*tea\s+sets?)|barware|serveware|dinner\w*|crockery|cutlery|jugs?\b|pitchers?|"
                         r"glass(?:es|ware)\b|spoons?|ladles?|aprons?|oven|pot\s?holders?|fridge|kettles?|carafes?|karaffe|decanters?|bottles?|coasters?|trivets?|lunch|jars?\b|thalis?|dabbas?|tiffins?|"
                         r"platters?|chopping|tumblers?|flasks?|kitchen|pots?\b|cake\s?stands?|tea\s?strainers?|spice\s+box(?:es)?|tableware|(?:cheese|serving)\s+boards?|glass\b|katoris?|chip\s?n\s?dip|casseroles?|handi\b|forks?\b|kni(?:fe|ves)\b|cleavers?|rolling\s+pins?|servers?\b|urns?\b|dining|roti\w*"),
    ("Furniture", r"tables?\b(?!\s+(?:vases?|clocks?|tops?|d[eé]cor|bells?|lamps?))|chairs?|stools?|bench(?:es)?|ottomans?|sofas?|beds?\b|consoles?|cabinets?|shel(?:f|ves)|desks?|racks?\b|trunks?\b|furniture|side\s?boards?|entertainment\s+units?|(?:glass\s+)?display\b|wardrobes?|headboards?|swings?|jhoolas?"),
    ("Boxes & storage", r"box(?:es)?\b|baskets?|storage|organi[sz]ers?|potlis?|bags?\b|pouch(?:es)?"),
    ("Decor & art", r"wall|hangings?|torans?|bandhanwars?|vases?|paintings?|art\b|arts?\s?prints?|artworks?|posters?|frames?|mirrors?|figurines?|statues?|sculptures?|show\s?pieces?|planters?|wreaths?|garlands?|"
                    r"ornaments?|(?:home\s?)?decor\w*|christmas|santa|(?:wind\s?)?chimes?|bells?\b|magnets?|hooks?|key\s?(?:holders?|chains?|rings?)|handi?\s?crafts?|clocks?|scrolls?|masks?\b|lamp|brass|wooden|"
                    r"gift\w*|flowers?|birds?\b|elephants?|holders?|stands?\b|knobs?|handles?|tiles?\b|shikaras?|tapestr(?:y|ies)|dhokra|dokra|ceramic|terracotta|damru|cross\b|cloches?"),
]
ATTR_LABELS_EXTRA = {"otype": "Type", "utype": "Type", "ntype": "Type", "jtype": "Type", "metal": "Base metal", "earring": "Earring style", "bangle_size": "Bangle size", "atype": "Type",
                     "hair": "Hair accessory", "belt": "Belt style", "hat": "Hat style"}

# 25 Dec: fabric per garment part, number of items, closure of the bottom
for _g in ("topfab", "botfab", "dupfab"):
    ATTR_RULES[_g] = ATTR_RULES["fabric"]
ATTR_RULES["closure"] = [
    ("Zip", r"zip\w*"),
    ("Drawstring", r"draw[\s-]?strings?|naa?das?\b|tie[\s-]?up\s+waist"),
    ("Slip-on / elasticated", r"slip[\s-]?on|pull[\s-]?on|elastic\w*"),
]
ATTR_RULES["shoe"] = [(v, r"(?!x)x") for v in SHOE_SIZES]    # from sizes_num
ATTR_RULES["waist"] = [(v, r"(?!x)x") for v in WAIST_SIZES]  # men's pants, from sizes_num
ATTR_RULES["utype"] = [(v, r"(?!x)x") for v in ("Unstitched suits", "Fabrics")]  # set in write_out
ATTR_RULES["items"] = [(v, r"(?!x)x") for v in ("1 item", "2 items", "3 items", "4 or more items")]  # counted by n_items()
COMPILED = {g: [(v, re.compile(r"\b(?:" + p + r")", re.I)) for v, p in rules] for g, rules in ATTR_RULES.items()}
_RULE_VALUES = {g: {v for v, _ in rules} for g, rules in ATTR_RULES.items()}
_FIRST_ONLY = ("ntype", "otype", "jtype", "earring", "atype", "hair", "belt", "hat")  # one value per product

# Which groups are shown / computed for which categories
GROUPS_FOR = {
    "Kurta sets": ["work", "print", "stitch", "items", "topfab", "botfab", "dupfab", "sleeve", "neck", "silhouette", "bottom", "closure", "dupatta", "occasion"],
    "Fabrics & unstitched suits": ["utype", "work", "print", "items", "fabric", "topfab", "botfab", "dupfab", "occasion"],
    "Kurtas": ["work", "print", "stitch", "items", "topfab", "sleeve", "neck", "silhouette", "occasion"],
    "Co-ord sets": ["work", "print", "stitch", "items", "topfab", "botfab", "sleeve", "neck", "bottom", "closure", "occasion"],
    "Dresses": ["work", "print", "stitch", "items", "fabric", "sleeve", "neck", "occasion"],
    "Tops & shirts": ["work", "print", "stitch", "items", "topfab", "sleeve", "neck", "occasion"],
    "Lehengas": ["work", "print", "stitch", "items", "topfab", "botfab", "dupfab", "sleeve", "closure", "occasion"],
    "Sarees": ["work", "print", "stitch", "items", "fabric", "occasion"],
    "Footwear": ["shoe"],
    "Pants": ["waist", "work", "print", "stitch", "items", "botfab", "bottom", "closure"],
    "Skirts": ["work", "print", "stitch", "items", "botfab", "closure"],
    "Jackets & overlays": ["work", "print", "stitch", "items", "topfab", "sleeve", "occasion"],
    "Dupattas": ["items", "fabric", "work", "print"],
    "Nightwear & loungewear": ["ntype", "stitch", "items", "topfab", "botfab", "sleeve", "closure", "print"],
    "Jewellery": ["jtype", "metal", "earring", "bangle_size"],
    "Accessories": ["atype", "hair", "belt", "hat"],
    "Other": ["otype"],
}

ATTR_RULES["gender"] = [("Women", r"(?!x)x"), ("Men", r"(?!x)x"), ("Kids", r"(?!x)x")]  # set by set_gender(), not by words
COMPILED["gender"] = []
_RULE_VALUES["gender"] = {"Women", "Men", "Kids"}
for _c in CATEGORIES:
    if _c not in EXCLUDED_CATEGORIES and _c not in ("Menswear", "Kidswear"):
        GROUPS_FOR[_c] = ["gender"] + [g for g in GROUPS_FOR.get(_c, []) if g != "gender"]

# Words that read like attributes but name a collection/person; strip before matching
NOISE = re.compile(r"\b(?:sheetal batra|silsila|gulshan bagh|rose\s?gold)\b", re.I)


def match_group(group, text):
    found = []
    for v, rx in COMPILED[group]:
        if rx.search(text):
            found.append(v)
    # "Embroidered"/"Printed" are catch-alls: drop them when a specific value matched
    if group == "work" and len(found) > 1 and "Embroidered & embellished" in found:
        found.remove("Embroidered & embellished")
    if group == "print":
        specific = [f for f in found if f not in ("Printed", "Solid")]
        if specific:
            found = specific
    return found


# Which groups count for which categories (others get no attributes)
ATTR_LABELS = {**ATTR_LABELS_EXTRA, "work": "Work & embroidery", "print": "Print & craft", "stitch": "Stitching", "items": "Number of items",
               "fabric": "Fabric", "topfab": "Topwear fabric", "botfab": "Bottom fabric", "dupfab": "Dupatta fabric", "gender": "Gender",
               "shoe": "Shoe size", "waist": "Waist (inches)",
               "silhouette": "Shape", "bottom": "Bottom style", "dupatta": "Dupatta",
               "neck": "Neckline", "sleeve": "Sleeves", "closure": "Bottom closure", "occasion": "Occasion"}
# From the title + product type only. Brand tags are too often store-wide
# collection labels ("Gota Patti Kurtis" on a plain kurta), so they are used
# only for occasion and unstitched.
_TAG_GROUPS = ("occasion", "stitch")
# Description text is used for these when the title doesn't say
_DESC_GROUPS = ("neck", "sleeve", "fabric", "metal", "closure")
_FABRIC_LINE = re.compile(r"(?:fabric|material|composition)\s*[:\-–]?\s*([^.;\n]{2,80})", re.I)


_PART = re.compile(r"\b(?:(?P<topfab>kurtas?|kurtis?|tops?|topwear|shirts?|blouses?|cholis?|tunics?|jackets?|kameez|anarkalis?|koti|shrugs?|capes?|suits?)"
                   r"|(?P<botfab>bottoms?(?:wear)?|pants?|palazzos?|trousers?|salwars?|shararas?|ghararas?|churidars?|leggings?|skirts?|lehengas?|ghagras?|dhotis?|pyjamas?|pajamas?|shorts)"
                   r"|(?P<dupfab>dupattas?|stoles?|odhnis?|chunnis?))\b", re.I)
_BOTTOM_CATS = {"Pants", "Skirts", "Lehengas"}


def title_fabrics(title, cat):
    """'Chanderi Kurta with Cotton Pants & Organza Dupatta' -> fabric per part. A fabric belongs to the garment named
    after it in the same phrase, else the one before it, else the main garment."""
    out = {}
    main = "botfab" if cat in _BOTTOM_CATS else "topfab"
    for seg in re.split(r"\b(?:with|and|paired)\b|[&+,;|/]", title or "", flags=re.I):
        parts = [(m.start(), m.lastgroup) for m in _PART.finditer(seg)]
        for v, rx in COMPILED["fabric"]:
            for m in rx.finditer(seg):
                after = [g for i, g in parts if i >= m.end()]
                before = [g for i, g in parts if i < m.start()]
                g = after[0] if after else before[-1] if before else main
                if v not in out.setdefault(g, []):
                    out[g].append(v)
    return out


def desc_fabrics(text):
    """'Kurta Fabric: Cotton, Bottom: Rayon' / 'Dupatta - Chiffon' -> fabric per part."""
    out, hits = {}, list(_PART.finditer(text))
    for n, m in enumerate(hits):
        end = min(m.end() + 70, hits[n + 1].start() if n + 1 < len(hits) else len(text))
        sep = re.match(r"\s*(?:fabric|material)?\s*(?:[:\-–]|\bis\b|\bin\b|\bmade\b)\s*([^.;\n]*)", text[m.end():end], re.I)
        for v in match_group("fabric", sep.group(1)) if sep else []:
            if v not in out.setdefault(m.lastgroup, []):
                out[m.lastgroup].append(v)
    return out


_NUM = {"one": 1, "single": 1, "two": 2, "three": 3, "four": 4, "five": 5}
_N = r"([1-9]|one|single|two|three|four|five)"
_ITEMS_RX = re.compile(rf"\b{_N}\s?-?\s?(?:pcs?|pieces?)\b|\b(?:set|pack|combo)\s+of\s+{_N}\b|"
                       rf"\b(?:number|no\.?)\s+of\s+(?:items?|pieces?|components?|products?)\s*[:\-–]?\s*{_N}\b", re.I)


def n_stated(text):
    m = _ITEMS_RX.search(text or "")
    w = next((x for x in m.groups() if x), "").lower() if m else ""
    return int(w) if w.isdigit() else _NUM.get(w)


def n_items(r, desc_n=None):
    """Items in the product: the number the brand states, else the garments the title names, else 1 for single garments."""
    title, cat = r.get("title") or "", r.get("category")
    n = n_stated(title) or desc_n
    if not n:
        parts = {m.lastgroup for m in _PART.finditer(title)}
        if cat == "Kurta sets" or r.get("utype") == "Unstitched suits":
            n = 3 if "dupfab" in parts else 2 if "botfab" in parts and "topfab" in parts else None
        elif cat == "Co-ord sets":
            n = 3 if "dupfab" in parts else 2
        elif cat == "Sarees":
            n = 2 if re.search(r"\b(with|&|and)\b.*\bblouse\b", title, re.I) else None
        elif cat in ("Kurtas", "Dresses", "Tops & shirts", "Pants", "Skirts", "Jackets & overlays", "Dupattas"):
            n = 1 if not re.search(r"\bsets?\b|\bcombo\b|\bpack\b", title, re.I) else None
    return None if not n else "1 item" if n == 1 else f"{n} items" if n < 4 else "4 or more items"


def desc_attrs(html):
    """Neckline / sleeves / fabric / crafts stated in a product description -> 'group:value|...'."""
    if not html:
        return ""
    text = BeautifulSoup(html, "html.parser").get_text(" ", strip=True)[:3000]
    found = []
    for g in ("neck", "sleeve", "metal"):
        found += [f"{g}:{v}" for v in match_group(g, text)]
    found += [f"{g}:{v}" for g, vs in desc_fabrics(text).items() for v in vs]
    found += [f"stitch:{v}" for v in match_group("stitch", re.sub(r"(?i)(un|semi)[\s-]?(un)?stitched\s+blouse|blouse[^.;:]{0,30}(un|semi)[\s-]?stitched", " ", text)) if v != "Ready to wear"]
    # closure: "bot" when said about the bottom or waist, "any" otherwise (used only for pants and skirts)
    for v, rx in COMPILED["closure"]:
        for m in rx.finditer(text):
            near = text[max(0, m.start() - 50):m.end() + 40]
            bot = re.search(r"waist|\b(bottoms?|pants?|palazzos?|trousers?|salwar|sharara|skirt|lehenga|churidar|pyjamas?)\b", near, re.I)
            found.append(f"{'closure' if bot else 'closure_any'}:{v}")
    n = n_stated(text)
    if n:
        found.append(f"n:{n}")
    fab = " ".join(m.group(1) for m in _FABRIC_LINE.finditer(text))
    found += [f"fabric:{v}" for v in match_group("fabric", fab)]
    found += [f"craft:{i}" for i in match_crafts(text)]
    # what the product is, from the first line of the description (Kisseh etc. put
    # "Pure Katan Silk Banarasi Saree" right under a name-only title)
    first = re.split(r"(?<=[.!?])\s|\n", text, maxsplit=1)[0][:200]
    cat = _what(first) or _what(text[:600])
    if cat:
        found.append(f"cat:{cat}")
    return "|".join(dict.fromkeys(found))


_OLD_VALUES = {"Short sleeves": "Half & short sleeves", "3/4 sleeves": "3/4 (quarter) sleeves"}  # saved before 25 Dec


def product_attrs(r):
    """All Indian-wear attributes for one record -> list of 'group:value'."""
    groups = [g for g in GROUPS_FOR.get(r.get("category"), []) if g != "gender"]
    gender = [f"gender:{g}" for g in (r.get("gender") or "Women").split("|")]   # "Women|Men" = a set for two
    if not groups:
        return gender
    base = NOISE.sub(" ", f"{r.get('title', '')} ; {r.get('product_type', '')}")
    tagtext = base + " ; " + (r.get("tags") or "").replace("|", " ; ")
    from_desc = {}
    for item in (r.get("desc_attrs") or "").split("|"):
        if ":" in item:
            g, v = item.split(":", 1)
            v = _OLD_VALUES.get(v, v)
            if g in ATTR_RULES and v not in _RULE_VALUES[g]:
                continue  # value saved by an older rule (e.g. fabric "Banarasi" before 25 Dec)
            from_desc.setdefault(g, []).append(v)
    out = []
    jtype = atype = None
    cat, tfab = r.get("category"), None
    for g in groups:
        if g == "utype":
            out += [f"utype:{r['utype']}"] if r.get("utype") else []
            continue
        if cat == FABRIC_CAT and (g == "fabric") == (r.get("utype") == UNSTITCHED) and g in ("fabric", "topfab", "botfab", "dupfab", "items"):
            continue  # loose fabric: one Fabric value; suits: fabric per part and number of items
        if g in ("shoe", "waist"):
            nums = [z for z in (r.get("sizes_num") or "").split("|") if z]
            vals = shoe_sizes(nums) if g == "shoe" else [z for z in nums if z in WAIST_SIZES] if r.get("gender") == "Men" else []
            out += [f"{g}:{v}" for v in vals]
            continue
        if g == "items":
            n = n_items(r, int(from_desc["n"][0]) if from_desc.get("n") else None)
            out += [f"items:{n}"] if n else []
            continue
        if g in ("topfab", "botfab", "dupfab"):
            tfab = title_fabrics(r.get("title"), cat) if tfab is None else tfab
            vals = tfab.get(g) or from_desc.get(g) or []
            whole = from_desc.get("fabric", [])  # one fabric for the whole product: the main garment's
            if not vals and len(whole) == 1 and g == ("botfab" if cat in _BOTTOM_CATS else "topfab"):
                vals = whole
            out += [f"{g}:{v}" for v in vals]
            continue
        if g == "bangle_size":
            if jtype != "Bangles":
                continue
            vals = match_group(g, (r.get("bangle_sizes") or "").replace("|", " ; ")) or ["Others"]
            out += [f"{g}:{v}" for v in vals]
            continue
        if g == "earring" and jtype != "Earrings":
            continue
        if g in _SUB_OF and atype != _SUB_OF[g]:
            continue
        vals = match_group(g, tagtext if g in _TAG_GROUPS else base)
        if g in _FIRST_ONLY:
            vals = vals[:1] or ["Others"]
        if g == "jtype":
            jtype = vals[0]
        if g == "atype":
            atype = vals[0]
        if not vals and g in _DESC_GROUPS:
            vals = from_desc.get(g, [])
        if g == "closure" and not vals and cat in ("Pants", "Skirts"):
            vals = from_desc.get("closure_any", [])
        if g == "stitch":
            if cat == "Sarees":  # "with unstitched blouse" is about the blouse
                vals = [v for v in vals if v not in ("Unstitched", "Semi-stitched")]
                extra = [v for v in from_desc.get(g, []) if v in ("Made to measure", "Customisable")]
            else:
                extra = from_desc.get(g, [])
            if "Unstitched" in vals or "Semi-stitched" in vals:
                extra = [v for v in extra if v not in ("Unstitched", "Semi-stitched")]
            vals = list(dict.fromkeys(vals + extra))
            if cat not in ("Sarees", "Lehengas") and not {"Unstitched", "Semi-stitched", "Ready to wear"} & set(vals):
                vals = ["Ready to wear"] + vals
        out += [f"{g}:{v}" for v in vals]
    out += [f"craft:{CRAFT_NAME[i]}" for i in product_crafts(r)]
    return gender + out


# ---------------------------------------------------------------------------
# CRAFTS: one fixed id per craft. Every clothing style gets one or more crafts,
# or exactly one bucket (embroidered / printed / solid / not specified).
# Matched on title + product type; the description is used only when the title
# names no craft. Brand tags and brand-wide defaults are NOT used.
# Hand fixes: data/craft_overrides.json  {"<product url>": {"add": [ids], "remove": [ids]}}
# Names / write-ups for each id: data/crafts.json
# ---------------------------------------------------------------------------
CRAFT_RULES = [  # (id, name, family, regex) - order = display order
    ("chikankari", "Chikankari", "Embroidery", r"chikan\w*|lucknowi"),
    ("gota-patti", "Gota patti", "Embroidery", r"gota|gotta"),
    ("zardozi", "Zari & zardozi", "Embroidery", r"zardo[sz]i|dabka|dabaka|tilla|marodi|kasab|zari\s?(?:work|embroider\w*)|zari\b(?!\s?(?:woven|weave|border|butti|buti))"),
    ("mukaish", "Mukaish & badla", "Embroidery", r"mukaish|mukesh|badla"),
    ("mirror-work", "Mirror work", "Embroidery", r"mirror|sheesha|shisha|abla\b"),
    ("aari", "Aari", "Embroidery", r"aari\b"),
    ("kantha", "Kantha", "Embroidery", r"kantha"),
    ("phulkari", "Phulkari", "Embroidery", r"phulkari"),
    ("kashmiri", "Kashmiri (sozni & kashida)", "Embroidery", r"sozni|kashida\w*|kashmiri"),
    ("kutch", "Kutch & Banjara", "Embroidery", r"kutch\w*|kachchh\w*|banjara|rabari"),
    ("thread-resham", "Thread & resham", "Embroidery", r"thread\s?work|resham|cross[- ]?stitch|french\s?knot"),
    ("sequins", "Sequins", "Embroidery", r"sequin\w*|sequen\w*|sitara"),
    ("beads-stones", "Beads, pearls & stones", "Embroidery", r"bead\w*|pearl\w*|moti\b|cut\s?dana|cutdana|kundan|crystal\w*|stone\s?work"),
    ("cutwork-applique", "Cutwork, applique & schiffli", "Embroidery", r"cut\s?work|appliqu\w*|patch\s?work|schiffli|eyelet|hakoba"),
    ("hand-block", "Hand block print", "Print & dye", r"hand[- ]?block|block[- ]?print\w*|blockprint\w*"),
    ("sanganeri", "Sanganeri", "Print & dye", r"sanganer\w*"),
    ("bagru", "Bagru", "Print & dye", r"bagru"),
    ("dabu", "Dabu", "Print & dye", r"dabu\b|daboo"),
    ("kalamkari", "Kalamkari", "Print & dye", r"kalamkari|kalmkari"),
    ("ajrakh", "Ajrakh", "Print & dye", r"ajrakh?\b"),
    ("bagh", "Bagh print", "Print & dye", r"bagh\s?print"),
    ("bandhani", "Bandhani", "Print & dye", r"bandhan[ie]|bandhej|bandej"),
    ("leheriya", "Leheriya", "Print & dye", r"lehe?riya|leheria|lehriya"),
    ("shibori", "Shibori & tie-dye", "Print & dye", r"tie[- ]?(?:and[- ])?dye\w*|shibori|clamp[- ]dye"),
    ("hand-painted", "Hand painted", "Print & dye", r"hand[- ]?paint\w*"),
    ("madhubani", "Madhubani", "Print & dye", r"madhubani"),
    ("pichwai", "Pichwai", "Print & dye", r"pichwai"),
    ("ikat", "Ikat", "Weave", r"ikat|ikkat|pochampall?y"),
    ("patola", "Patola", "Weave", r"patola"),
    ("banarasi", "Banarasi", "Weave", r"banaras\w*|benaras\w*"),
    ("kanjeevaram", "Kanjeevaram", "Weave", r"kanj[ie]e?varam|kanchipuram|kanchi\s?pattu"),
    ("paithani", "Paithani", "Weave", r"paithani"),
    ("jamdani", "Jamdani", "Weave", r"jamdani"),
    ("chanderi", "Chanderi", "Weave", r"chanderi"),
    ("maheshwari", "Maheshwari", "Weave", r"maheshwari(?!\s+in\b)"),  # "<Name> Maheshwari in ..." = a person
    ("kota-doria", "Kota doria", "Weave", r"kota\s?doriy?a|kota\b"),
    ("khadi", "Khadi", "Weave", r"khadi"),
    ("handloom", "Handloom (other)", "Weave", r"handloom|hand[- ]?woven"),
    ("jacquard-brocade", "Jacquard & brocade", "Weave", r"jacquard|jaquard|brocade"),
]
CRAFT_BUCKETS = [  # only when no craft matched; first match wins
    ("embroidered", "Embroidered (other)", r"embroider\w*|embelli\w*|hand\s?work|handwork"),
    ("printed", "Printed (other)", r"print\w*|floral|paisley|geometric|abstract|stripe\w*|check\w*|polka|motif\w*"),
    ("solid", "Solid & plain", r"solid|plain"),
]
NOT_SPECIFIED = ("not-specified", "Not specified")
# "Bandhani print", "Ajrakh pattern" = printed imitations: not the craft, goes to Printed (other)
_CRAFT_IMITATION = re.compile(r"\b(?:bandhan[ie]|bandhej|bandej|lehe?riya|leheria|ajrakh?|ikat|ikkat|patola|kalamkari|kalmkari|"
                              r"shibori|tie[- ]?dye\w*|chikan\w*|madhubani|pichwai|banaras\w*|benaras\w*)\s?(?:style\s)?"
                              r"(?:print\w*|pattern\w*|design\w*|inspired)\b", re.I)
_CRAFT_RX = [(i, re.compile(r"\b(?:" + p + r")", re.I)) for i, _, _, p in CRAFT_RULES]
_BUCKET_RX = [(i, re.compile(r"\b(?:" + p + r")", re.I)) for i, _, p in CRAFT_BUCKETS]
CRAFT_IDS = [i for i, _, _, _ in CRAFT_RULES]
CRAFT_NAME = {i: n for i, n, _, _ in CRAFT_RULES}
CRAFT_NAME.update({i: n for i, n, _ in CRAFT_BUCKETS})
CRAFT_NAME[NOT_SPECIFIED[0]] = NOT_SPECIFIED[1]
CRAFT_ORDER = [CRAFT_NAME[i] for i in CRAFT_NAME]
# Only these categories get crafts (tiles, craft pages, Others). Bottoms, jackets, accessories etc. stay out.
CRAFT_CATEGORIES = {"Kurtas", "Kurta sets", "Fabrics & unstitched suits", "Sarees", "Co-ord sets", "Dresses", "Tops & shirts", "Lehengas"}
CRAFT_OVERRIDES_FILE = "data/craft_overrides.json"
CRAFT_INFO_FILE = "data/crafts.json"


def match_crafts(text):
    """Craft ids named in a piece of text (imitation prints removed first)."""
    text = _CRAFT_IMITATION.sub(" print ", text or "")
    return [i for i, rx in _CRAFT_RX if rx.search(text)]


def _load_json(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


_OVERRIDES = None


def product_crafts(r):
    """Craft ids for one record: title/type first, then description, then hand fixes, else one bucket."""
    global _OVERRIDES
    if _OVERRIDES is None:
        _OVERRIDES = {k: v for k, v in _load_json(CRAFT_OVERRIDES_FILE, {}).items() if not k.startswith("_")}
    if r.get("category") not in CRAFT_CATEGORIES or r.get("utype") == "Fabrics":
        return []
    text = NOISE.sub(" ", f"{r.get('title', '')} ; {r.get('product_type', '')}")
    ids = match_crafts(text)
    if not ids:  # crafts found in the description at scrape time, stored as craft:<id>
        ids = [v for g, _, v in (x.partition(":") for x in (r.get("desc_attrs") or "").split("|"))
               if g == "craft" and v in CRAFT_NAME]
    fix = _OVERRIDES.get(r.get("url") or "")
    if fix:
        drop = set(fix.get("remove", []))
        ids = [i for i in ids if i not in drop] + [i for i in fix.get("add", []) if i not in ids]
    ids = [i for i in ids if i in CRAFT_IDS]
    if ids:
        return ids
    bucket_text = _CRAFT_IMITATION.sub(" print ", text)
    for i, rx in _BUCKET_RX:
        if rx.search(bucket_text):
            return [i]
    return [NOT_SPECIFIED[0]]


def to_num(x):
    if x in (None, ""):
        return None
    try:
        return float(str(x).replace(",", ""))
    except ValueError:
        return None


def disc(price, mrp):
    if price and mrp and mrp > price:
        return round((mrp - price) / mrp * 100)
    return 0


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# Shopify
# ---------------------------------------------------------------------------
def parse_shopify_product(p, base, source):
    opts = [o.get("name", "").strip().lower() for o in p.get("options", [])]
    size_idx = next((i for i, n in enumerate(opts) if is_size_option(n)), None)
    col_idx = next((i for i, n in enumerate(opts) if is_colour_option(n)), None)

    variants = p.get("variants", [])
    # price and MRP of ONE size a shopper can buy: the cheapest in stock (cheapest of all if sold out)
    priced = [v for v in variants if to_num(v.get("price"))]
    priced = [v for v in priced if v.get("available")] or priced
    best = min(priced, key=lambda v: to_num(v["price"])) if priced else {}
    price = to_num(best.get("price"))
    mrp = max(to_num(best.get("compare_at_price")) or 0, price or 0) or None

    def opt(v, i):
        return v.get(f"option{i + 1}") if i is not None else None

    sizes_all, sizes_avail, colours = [], [], []
    for v in variants:
        s = opt(v, size_idx)
        if s and s not in sizes_all:
            sizes_all.append(s)
        if s and v.get("available") and s not in sizes_avail:
            sizes_avail.append(s)
        c = opt(v, col_idx)
        if c and c not in colours:
            colours.append(c)

    tags = p.get("tags", [])
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",") if t.strip()]

    imgs = p.get("images") or []
    return {
        "source": source,
        "category": classify(p.get("title", ""), p.get("product_type", ""), " ".join(tags), sizes="|".join(normalise_sizes(sizes_all))),
        "product_type": p.get("product_type", ""),
        "product_id": str(p.get("id")),
        "title": p.get("title", "").strip(),
        "brand": p.get("vendor") or source,
        "url": f"{base.rstrip('/')}/products/{p.get('handle')}",
        "price": price,
        "mrp": mrp,
        "discount_pct": disc(price, mrp),
        "sizes_available": "|".join(normalise_sizes(sizes_avail)),
        "sizes_all": "|".join(normalise_sizes(sizes_all)),
        "sizes_num": "|".join(number_sizes(sizes_avail)),
        "bangle_sizes": "|".join(bangle_sizes(sizes_all)),
        "colour": colour_for(colours[0] if colours else "", p.get("title", "")),
        "colour_raw": "|".join(colours),
        "in_stock": any(v.get("available") for v in variants),
        "image": imgs[0]["src"] if imgs else "",
        "tags": "|".join(tags),
        "desc_attrs": desc_attrs(p.get("body_html")),
        "published_at": p.get("published_at") or p.get("created_at") or "",
        "scraped_at": now(),
    }


def scrape_shopify(f, cfg):
    base = cfg["base"].rstrip("/")
    out, page = [], 1
    while True:
        try:
            r = f.get(f"{base}/products.json", params={"limit": 250, "page": page})
            products = r.json().get("products", [])
        except Exception as e:
            if page == 1:
                raise
            # Shopify stops paging after page 100 (25,000 products); keep what we have
            print(f"  stopped at page {page} ({e}); keeping {len(out)} products")
            break
        if not products:
            break
        for p in products:
            if SKIP_TYPES.search(p.get("product_type", "") + " " + p.get("title", "")):
                continue
            out.append(parse_shopify_product(p, base, cfg["source"]))
        print(f"  page {page}: {len(products)} products")
        if len(products) < 250:
            break
        page += 1
    return out


# ---------------------------------------------------------------------------
# WooCommerce (WordPress shops): public Store API, /wp-json/wc/store/v1/products
# ---------------------------------------------------------------------------
def _woo_money(prices, key):
    v = (prices or {}).get(key)
    if v in (None, ""):
        return None
    try:
        return int(v) / (10 ** int((prices or {}).get("currency_minor_unit", 2)))
    except (TypeError, ValueError):
        return None


def parse_woo_product(p, source):
    prices = p.get("prices") or {}
    price = _woo_money(prices, "price")
    mrp = _woo_money(prices, "regular_price") or price
    sizes, colours = [], []
    for a in p.get("attributes") or []:
        name = (a.get("name") or "").lower()
        terms = [t.get("name", "") for t in a.get("terms") or []]
        if "size" in name:
            sizes += terms
        elif "colo" in name:
            colours += terms
    cats = " ".join(c.get("name", "") for c in p.get("categories") or [])
    title = BeautifulSoup(p.get("name") or "", "html.parser").get_text().strip()
    imgs = p.get("images") or []
    in_stock = bool(p.get("is_in_stock", True))
    sz = normalise_sizes(sizes)
    return {
        "source": source,
        "category": classify(title, cats, sizes="|".join(sz)),
        "product_type": cats,
        "product_id": str(p.get("id")),
        "title": title,
        "brand": source,
        "url": p.get("permalink") or "",
        "price": price,
        "mrp": mrp,
        "discount_pct": disc(price, mrp),
        # the listing API doesn't say which sizes are in stock, so show all
        "sizes_available": "|".join(sz) if in_stock else "",
        "sizes_all": "|".join(sz),
        "sizes_num": "|".join(number_sizes(sizes)) if in_stock else "",
        "colour": colour_for(colours[0] if colours else "", title),
        "colour_raw": "|".join(colours),
        "in_stock": in_stock,
        "image": imgs[0].get("src", "") if imgs else "",
        "tags": "|".join(t.get("name", "") for t in p.get("tags") or []),
        "desc_attrs": desc_attrs((p.get("short_description") or "") + " " + (p.get("description") or "")),
        "published_at": "",
        "scraped_at": now(),
    }


def scrape_woocommerce(f, cfg, max_pages=200):
    base = cfg["base"].rstrip("/")
    out, page = [], 1
    while page <= max_pages:
        r = f.get(f"{base}/wp-json/wc/store/v1/products", params={"per_page": 100, "page": page})
        items = r.json()
        if not isinstance(items, list) or not items:
            break
        out += [parse_woo_product(p, cfg["source"]) for p in items if p.get("prices")]
        print(f"  page {page}: {len(items)} products")
        if len(items) < 100:
            break
        page += 1
    return out


# ---------------------------------------------------------------------------
# Zlaata (server-rendered HTML)
# Product links look like: /zlaata-india/<cat>/<slug>/<id>/select
# Price text looks like:   "₹1649 ₹3188 (48% OFF)"  or  "₹2299"
# Parsing is anchored on the link pattern, not CSS class names, so it
# survives most theme changes.
# ---------------------------------------------------------------------------
ZLAATA_LINK = re.compile(r"/zlaata-india/([^/]+)/[^/]+/(\d+)/select/?$")
RUPEE = re.compile(r"₹\s*([\d,]+(?:\.\d+)?)")


def find_card(a):
    """Walk up from a product link to the smallest ancestor holding a ₹ price."""
    node = a
    for _ in range(6):
        if node.parent is None:
            break
        node = node.parent
        if "₹" in node.get_text(" ", strip=True):
            return node
    return a


def parse_zlaata_page(html, page_url):
    soup = BeautifulSoup(html, "html.parser")
    seen, items = set(), {}
    for a in soup.find_all("a", href=True):
        href = urljoin(page_url, a["href"])
        m = ZLAATA_LINK.search(urlparse(href).path)
        if not m:
            continue
        zcat, pid = m.group(1), m.group(2)
        card = find_card(a)
        rec = items.get(pid)
        if rec is None:
            rec = {"source": "Zlaata", "category": "", "product_type": zcat, "product_id": pid,
                   "title": "", "brand": "Zlaata", "url": href, "price": None,
                   "mrp": None, "discount_pct": 0, "sizes_available": "",
                   "sizes_all": "", "colour": "", "colour_raw": "", "in_stock": True,
                   "image": "", "tags": "", "scraped_at": now()}
            items[pid] = rec
        # title: link text, else img alt, else title attr
        text = a.get_text(" ", strip=True)
        if text and "₹" not in text and len(text) > len(rec["title"]):
            rec["title"] = text
        img = (a.find("img") or card.find("img"))
        if img and not rec["image"]:
            src = img.get("data-src") or img.get("src") or ""
            if src and not src.startswith("data:"):
                rec["image"] = urljoin(page_url, src)
            if not rec["title"] and img.get("alt"):
                rec["title"] = img["alt"].strip()
        if rec["price"] is None and pid not in seen:
            nums = [to_num(n) for n in RUPEE.findall(card.get_text(" ", strip=True))]
            nums = [n for n in nums if n]
            if nums:
                rec["price"] = nums[0]
                rec["mrp"] = nums[1] if len(nums) > 1 and nums[1] > nums[0] else nums[0]
                rec["discount_pct"] = disc(rec["price"], rec["mrp"])
                seen.add(pid)
        ct = card.get_text(" ", strip=True).lower()
        if "sold out" in ct or "out of stock" in ct:
            rec["in_stock"] = False
    for rec in items.values():
        if not rec["title"]:  # fall back to slug
            slug = urlparse(rec["url"]).path.rstrip("/").split("/")[-3]
            rec["title"] = slug.replace("-", " ").title()
        rec["colour"] = colour_for("", rec["title"])
        rec["category"] = classify(rec["title"], hint=ZLAATA_CATEGORY.get(rec["product_type"]))
    return list(items.values())


def scrape_zlaata(f, cfg, max_pages=150):
    out, ids = [], set()
    for url in cfg["urls"]:
        page = 1
        while page <= max_pages:
            r = f.get(url, params={"page": page})
            items = parse_zlaata_page(r.text, r.url)
            new = [i for i in items if i["product_id"] not in ids]
            print(f"  {urlparse(url).path.rsplit('/', 1)[-1]} page {page}: {len(new)} new products")
            if not new:
                break
            ids.update(i["product_id"] for i in new)
            out.extend(new)
            page += 1
    return out


# ---------------------------------------------------------------------------
_PHOTO = None
_img_key = lambda u: re.sub(r"^https?:", "", u).split("?")[0]
_PHOTO_CAT = {"Kurta set": "Kurta sets", "Saree": "Sarees", "Lehenga": "Lehengas", "Kurta": "Kurtas", "Dress": "Dresses",
              "Co-ord set": "Co-ord sets", "Top": "Tops & shirts", "Jacket": "Jackets & overlays", "Footwear": "Footwear"}


_GENDER = None


def photo_shows_man(r):
    """Free image check (data/image_gender.json.gz): photo >= 85% a man, and the title doesn't say women.
    Wrongly hidden? Put the product link in data/category_overrides.json."""
    global _GENDER
    if _GENDER is None:
        try:
            with gzip.open("data/image_gender.json.gz", "rt") as fh:
                _GENDER = {_img_key(k): v for k, v in json.load(fh).items()}
        except (OSError, ValueError):
            _GENDER = {}
    g = _GENDER.get(_img_key(r.get("image") or ""))
    if not (g and g[0] >= 0.85) or _WOMEN_RX.search(r.get("title") or ""):
        return False
    s = f"{r.get('tags') or ''}|{r.get('product_type') or ''}"
    t = {x.strip().lower() for x in (r.get("tags") or "").split("|")}
    if _MEN_RX.search(s) and not (t & _WOMEN_TAGS):  # photo + a men tag (Tjori "Gender_Men"); men+women tags = unisex, keep
        return True
    # photo alone: only for brands that sell menswear, and no women/unisex tag on the product.
    # Women-only labels (Gulabo Jaipur, Sheetal Batra, Dupatta Bazaar...) never lose a product on the photo alone.
    return r.get("source") in _MEN_BRANDS and not _WOMEN_RX.search(s)


_AGE = None
# Off after the 23 Nov review: the real child-model hits (Aachho Little Joys, Aurelia girls' sets) are caught by their
# tags; the rest are adult styles from women's labels. The photo list stays in data/image_kids.csv for review.
KIDS_PHOTO_HIDE = False


def photo_shows_child(r):
    """Free image check (data/image_age.json.gz: [p_child, p_adult, p_innerwear, p_none]): photo >= 85% a child,
    only for brands that sell kidswear, and no women/adult word on the product. Wrongly hidden? -> category_overrides.json."""
    global _AGE
    if _AGE is None:
        try:
            with gzip.open("data/image_age.json.gz", "rt") as fh:
                _AGE = {_img_key(k): v for k, v in json.load(fh).items()}
        except (OSError, ValueError):
            _AGE = {}
    a = _AGE.get(_img_key(r.get("image") or ""))
    if not KIDS_PHOTO_HIDE or not (a and a[0] >= 0.85) or r.get("source") not in _KID_BRANDS:
        return False
    return not _WOMEN_RX.search(f"{r.get('tags') or ''}|{r.get('product_type') or ''}|{r.get('title') or ''}")

_PHOTO_NOT_CLOTHES = {"Jewellery": "Jewellery", "Footwear": "Footwear", "Home": "Home & gifts"}
_CLOTHES = {"Kurta sets", "Co-ord sets", "Kurtas", "Dresses", "Tops & shirts", "Lehengas", "Sarees", "Pants", "Skirts",
            "Jackets & overlays", "Nightwear & loungewear"}


def placed_from_description_or_photo(r):
    """For a product whose title, type and tags name no garment: the photo and the description decide together.
    The photo (>= 90% sure) wins when they differ, because a description often opens with one piece of the outfit
    ("Trouser: ..."); a description that says Kurta sets stands. Without a sure photo, the description decides."""
    global _PHOTO
    if _PHOTO is None:
        try:
            with gzip.open("data/image_checks.json.gz", "rt") as fh:
                _PHOTO = {_img_key(k): v for k, v in json.load(fh).items()}
        except (OSError, ValueError):
            _PHOTO = {}
    desc = next((x[4:] for x in (r.get("desc_attrs") or "").split("|") if x.startswith("cat:") and (x[4:] in CATEGORIES or x[4:] == "Fabrics")
                 and x[4:] != "Innerwear"), None)   # "keeps your lingerie tidy" describes a travel case
    res = _PHOTO.get(_img_key(r.get("image") or ""))
    if res and res[1] >= 0.9 and res[0] in _PHOTO_NOT_CLOTHES:
        return _PHOTO_NOT_CLOTHES[res[0]]  # 25 Dec: rings the photo knew at 100% were filed as kurta sets by their description
    photo = _PHOTO_CAT.get(res[0]) if res and res[1] >= 0.9 else None
    return desc if desc == "Kurta sets" else photo or desc


def photo_says_not_clothes(r):
    """Jewellery, footwear or home goods sitting in a clothing category: trust a sure photo (>= 90%), but only when
    the title names no garment, so the category came from noisy tags or type. (Bag and Innerwear are left out:
    the check mistakes folded sarees for bags and blouses for innerwear.)"""
    if r["category"] not in _CLOTHES or _what(r.get("title") or ""):
        return None
    placed_from_description_or_photo(r)  # loads the photo results
    res = _PHOTO.get(_img_key(r.get("image") or ""))
    return _PHOTO_NOT_CLOTHES.get(res[0]) if res and res[1] >= 0.9 else None


# Two signals beat one word in the title (25 Dec). The photo check had flagged rings and perfume, but only in a report.
# 1. The brand's own type names jewellery / bags / footwear / home goods and no garment: "Ear Tops" (type Earrings).
# 2. A sure photo (>= 90%) agrees with an item word in the title or type: "The Midi Disco" (type Bags, photo: bag).
_CUFF = _R(r"\b(cuffs?|ear\s?tops?|ear\s?cuffs?|jada\s?billai)\b")
_HOME_ITEM = _R(r"\b(fridge|(table|farsi)\s+runners?|wall\s?hooks?|lampshades?|mats|tissue\s+box(es)?|side\s+tables?|beds?\s+with(out)?\s+storage|paper\s+bags?(?!.*\b(trousers?|pants?)\b))\b")


def item_from_type_or_photo(r):
    title, ptype = r.get("title") or "", r.get("product_type") or ""
    if r["category"] not in _CLOTHES and r["category"] != "Fabrics":
        return None
    if _HOME_ITEM.search(f"{title} {ptype}"):
        return "Home & gifts"
    garment_type = any(_G[k].search(ptype) for k in ("lehenga", "saree", "material", "kurta", "suit", "top", "bottom", "dress", "jacket", "coord", "night"))
    if ptype and not garment_type:
        for rx, cat in ((_JEWEL_ITEM, "Jewellery"), (_BAGS, "Bags"), (_FOOTWEAR, "Footwear")):
            if rx.search(ptype) and not re.search(r"\bsilk\b", ptype, re.I):   # "Semi Raw Silk Neckpiece" at Prashanti is a saree
                if cat == "Bags" and any(_G[k].search(title) for k in ("kurta", "suit", "bottom", "dress", "top")) and not (
                        _BAGS.search(title) and not _G["bottom"].search(title)):
                    continue  # "Farshi Set with Potli" filed under Handbag; the photo decides below
                return cat
    placed_from_description_or_photo(r)  # loads the photo results
    res = _PHOTO.get(_img_key(r.get("image") or ""))
    if res and res[1] >= 0.9:
        words = f"{title} {ptype}"
        if res[0] == "Jewellery" and (_JEWELLERY.search(words) or _CUFF.search(words)):
            return "Jewellery"
        if res[0] == "Bag" and _BAGS.search(words) and not _G["saree"].search(title) and not _G["bottom"].search(title):
            return "Bags"
        if res[0] == "Footwear" and _FOOTWEAR.search(words):
            return "Footwear"
        if res[0] == "Home" and _HOME.search(words) and not garment_type and not any(
                _G[k].search(title) for k in ("lehenga", "saree", "material", "kurta", "suit", "dress", "dupatta", "stole")):
            return "Home & gifts"
    return None


_SET_LAST = _R(r"\bsets?\b")


def accessory_is_clothing(r):
    """Clothes sold "with belt / bow tie / tassels" are not accessories: the brand's own type or the words before
    "with" name the garment. Returns the garment category, or None for a real accessory."""
    title, ptype = r.get("title") or "", r.get("product_type") or ""
    if re.search(r"(?i)\b(earr?ings?|jhumk[ai]s?|necklaces?|bracelets?|chokers?)\b", title) and not re.search(r"(?i)\bhair\b", title):
        return "Jewellery"  # "Bow Earrings"
    if re.search(r"\bbelts?\W*$", title, re.I) and not re.search(r"\bwith\s+belts?\W*$", title, re.I):
        return None  # "Afra - Belt" is the belt of the Afra set, "Ripple Metal Belt" is a belt whatever its type says
    head = _NOT_NECKTIE.sub(" ", _no_name_words(re.split(r"(?i)\b(?:with|featuring|having)\b|&|\+", title)[0]))
    for text in (ptype, head):
        if text and _names_garment(text):
            cat = _what(re.sub(r"(?i)\b(belts?|tassels?|bows?)\b", " ", text))
            if cat in _CLOTHES:
                return cat
    if _FOOTWEAR.search(ptype):
        return "Footwear"
    if re.search(r"(?i)\bwith\b.*\b(belt|tassels?|bow)\b|\bskirt set\b", title) and _SET_LAST.search(f"{head} {ptype}"):
        return "Co-ord sets"
    return None


# "Other" is emptied (25 Dec): clothes and accessories the main rules don't name go to their category; what is left
# (furniture, food, stationery, crockery, service charges, demo listings) is not shown.
_OTHER_RULES = [(_R(p), c) for p, c in (
    (r"\bslips?\b|\bcamisoles?\b|\bnursing\s+covers?\b", "Innerwear"),
    (r"\bswim\s?wear\b|\bswim\s?suits?\b|\bbikinis?\b|\bactive\s?wear\b", "Other"),   # stay in Other: Garima, 25 Dec, do not hide
    (r"\b(neck\s?pieces?|lariats?|jaap\s+mala)\b", "Jewellery"),
    (r"\bfanny\s+packs?\b|\bvanity\b|\bwristlets?\b|\btravel\s+(cases?|organi[sz]ers?)\b", "Bags"),
    (r"\bband\s?galas?\b|\bbundgalas?\b|\bboleros?\b|\btux(edos?)?\b", "Jackets & overlays"),
    (r"\bjumpers?\b|\byorkers?\b|\bbody\s?suits?\b", "Tops & shirts"),
    (r"\bleather\s+drivers?\b|\bflats\b|\bclogs?\b|\bblock\s+heels?\b", "Footwear"),
    (r"\bdush?alas?\b", "Dupattas"),
    (r"\bkaftaans?\b", "Kurtas"),
    (r"\bafgani\s+sets?\b", "Kurta sets"),
    (r"\b(head\s?bands?|hair\s?bands?|bandanas?|juda|parandis?|charms?|pocket\s+squares?|beanies?|mittens?|mitts|warmers?|bindis?|kaleeras?|kaliras?|"
     r"(card|passport)\s+holders?|spec\s+cases?|(phone\s+)?cords?(?!\s+set))\b", "Accessories"),
    (r"\bpre-?\s?drap(e|ed|ing)\b", "Home & gifts"),
    (r"\bkotis?\b|\btrench\b", "Jackets & overlays"),
    (r"\bmocc?as?s?ins?\b", "Footwear"),
    (r"\bpavadai?s?\b", "Lehengas"),
    (r"\b(frocks?|rompers?|dungarees?|abayas?)\b", "Dresses"),
    (r"\b(polos?|shackets?)\b", "Tops & shirts"),
    (r"\bouter\s?wear\b", "Jackets & overlays"),
    (r"\b(chinos?|shalwars?)\b", "Pants"),
    (r"\b(dupp?att?as?|shelas?|lohis?|ruanas?|drapes?)\b", "Dupattas"),
    (r"\bpaithanis?\b|\bilkal\b", "Sarees"),
    (r"\bkhurtas?\b|\bkurtha\b", "Kurtas"),
    (r"\bindo[- ]?western\b|\bethnic\s+(ensemble|sets?)\b", "Kurta sets"),
    (r"\b(fusion|cord|nova|outfit)\s+sets?\b|\bco-?ordinates?\b", "Co-ord sets"),
)]


_PHOTO_ITEM = {**_PHOTO_CAT, "Dupatta / stole": "Dupattas", "Bottom": "Pants", "Fabric": "Fabrics", "Bag": "Bags", "Jewellery": "Jewellery"}
_TEXTILE = _R(r"\b(silks?|cottons?|tussar|georgette|organza|chiffon|linen|crepe|satin|kora|chanderi|banarasi|kanchipuram|kanjivaram)\b")


def _type_is_home(ptype):
    """"Silk Cushion Covers" is; "Tussar Silk With Pen Kalamkari" isn't: next to a textile, the home word must come last."""
    hits = [m for rx in (_HOME, _FOOD) for m in rx.finditer(ptype)]
    return bool(hits) and (not _TEXTILE.search(ptype) or any(m.end() == len(ptype.rstrip()) for m in hits))


# Entries nobody can buy: payment links, fees, tailoring extras, bookings, banners ("add" cards), free gifts, dummies
_NOT_BUYABLE = _R(r"\b(partial\s+payment|(book\s+(an\s+)?)?appointments?|vouchers?|charges?|fees?|cod[- ]fees?|bidding|picot?|falls?|falls?\s+attached|customi[sz](e|ation|ing)|alterations?|personali[sz](ation|ed\s+message)|"
                  r"dummy|workshops?|surprise\s+gifts?|free\s+gifts?|pickup\s+in\s?store|site[- ]reviews?|gift\s?cards?|e-?gift|shipping|insurance|pre-?\s?drap(e|ed|ing))\b|^\W*add\s+(inner|pocket|full|lining|sleeves?)")
_NOT_BUYABLE_TYPE = _R(r"^\W*(add|free\s+gift|event|size\s+alterations?|falls?\s*(&|and)\s*pico|mc-hidden-fee|add\s+.*)\W*$")


def park_in_other(r):
    """Real products that aren't clothes or accessories show under Other, with a Type (Garima, 28 Dec: all home goods, treated the same),
    and so do products whose name and type say nothing clear ("Champagne Beige"). Food, beauty and baby care stay off the site."""
    title, ptype = r.get("title") or "", r.get("product_type") or ""
    head = f"{title} {ptype}"
    if not ((r.get("price") or 0) > 1 and r.get("image")) or re.search(r"\bgift_cards?\b", r.get("tags") or "", re.I) \
            or _BABY_CARE.search(head) or _NONSALE.search(head) or _NOT_BUYABLE.search(head) or _NOT_BUYABLE_TYPE.search(ptype) \
            or _SERVICE_TYPE.search(ptype) or not_a_product(title, ptype) or re.search(r"^\W*(add|send)\b|\beasify_addon|\boffline\s+products?\b|\bfreebies?\b|\btwo\s+field\b|\bdemo\s+products?\b|\bpress\s+service\b|^\W*(\d{6,}|ready\s+to\s+wear)\W*$", f"{title} {ptype}", re.I):
        return False
    return not eat_or_apply(title, ptype)


def eat_or_apply(title, ptype):
    """Food, perfume and beauty: not shown. Home fragrance (candles, incense, room sprays) is a home good."""
    if _BEAUTY_FOOD.search(f"{title} {ptype}") or re.fullmatch(r"\W*(fragrances?|health\s*&(amp;)?\s*beauty|scrubs?|face\s?(packs?|gels?|masks?|wash|care|creams?))\W*", ptype, re.I) \
            or re.search(r"\b(food|chill?i+(es)?|saffron|spices?|masalas?)\b", ptype, re.I) and not match_group("otype", ptype):
        return True
    return bool(re.search(r"\b\d+\s?(gms?|g|kgs?|ml|caps|ib)\b", title, re.I)) and not match_group("otype", title)


# To eat or put on the skin. "Chutney Bowl", "Cookie Tray" and "Soap Dish" are home goods: the thing it is follows the word.
_BEAUTY_FOOD = _R(r"\b(perfumes?|(eau\s+de\s+)?parfums?|colognes?|body\s?mists?|attars?|lipsticks?|kajal|sindoor|moisturi[sz]ers?|face\s?(wash|packs?|creams?|serums?)|serums?|lip\s?balms?|"
                  r"skin\s?care|body\s?(oil|lotion|butter|scrub)s?|hair\s?oils?|shampoos?|conditioners?|soaps?|under\s?eye|capsules?|"
                  r"podi|pickles?|chutneys?|namkeen|papad|appalams?|dry\s?fruits?|snacks?|sweets|chocolates?|cookies?|(herbal|green|black|masala|darjeeling|assam)\s+tea|tea\s+(dip\s+)?bags?|infusion|(neck|night|day|hand|eye|foot)\s+cream|liquorice|ayurvedic)\b"
                  r"(?!\W+(?:\w+\W+)?(bowls?|trays?|plates?|jars?|platters?|pots?|cups?|mugs?|towels?|dish(es)?|dispensers?|holders?|stands?|cases?|servers?|spoons?|cos(y|ies)|bottles?)\b)")


_COLOUR_FOOD = _R(r"\b(cream|coffee|honey|tea|masala|ghee|bottle|brass|spices?|chocolate|pickles?)\b(?!\s+(cushions?|mugs?|sets?\s+of))")


def colour_not_home(r):
    """"Noor Cream Flats", "Coffee Brown Pure Kanchipuram Silk": the word is a colour. Read the name again without it, like any other product."""
    title, ptype = r.get("title") or "", r.get("product_type") or ""
    if match_group("otype", f"{title} {ptype}") or not park_in_other(r):
        return None
    t = _COLOUR_FOOD.sub("beige", title)
    for text in (t, ptype):
        for rx, cat in _OTHER_RULES:
            if rx.search(text) and cat not in EXCLUDED_CATEGORIES:
                return cat
    if re.search(r"\b(flats?|slid(e|er)s?|ballerinas?|platforms?|wedges?)\b", f"{title} {ptype}", re.I):
        return "Footwear"
    if t == title:
        return None
    cat = classify(t, ptype, (r.get("tags") or "").replace("|", " "), sizes=r.get("sizes_all") or "")
    if cat == "Other":
        res = (_PHOTO or {}).get(_img_key(r.get("image") or ""))
        cat = _PHOTO_ITEM.get(res[0]) if res and res[1] >= 0.5 else None
    return cat if cat not in EXCLUDED_CATEGORIES and cat not in ("Menswear", "Kidswear") else None


_ITEMS = {"Jewellery", "Footwear", "Bags", "Accessories"}
_ALSO_STYLE = _R(r"\b(sandal|kundan|polki|cuffs?|chokers?|payal|pendants?|bows?|tassels?)\b")   # item words that also name a colour, craft or detail


def type_beats_word(r):
    """The brand's own type outranks one loose word in the name: "Ring Motif" stoles aren't jewellery, "Fabric & Wood Danglers" aren't cloth."""
    title, cat, typed = r.get("title") or "", r["category"], _what(r.get("product_type") or "")
    if not typed or typed == "Home & gifts" or (cat in _ITEMS) == (typed in _ITEMS):
        return None
    if typed in _ITEMS:
        only_bagh = cat == "Dupattas" and not (_G["dupatta"].search(title) or _G["stole"].search(title))
        return typed if cat == "Fabrics" or only_bagh or (typed == "Accessories" and _BAG_ETC.search(title)) else None
    if _BAGS.search(r.get("product_type") or ""):   # "Top Handle Bag" is a bag, not a top
        return None
    rest = _ALSO_STYLE.sub(" ", title)
    if typed in ("Dupattas", "Fabrics"):
        rest = re.sub(r"\brings?\b", " ", rest, flags=re.I)
    return None if any(rx.search(rest) for rx in (_FOOTWEAR, _JEWELLERY, _BAGS, _BAG_ETC, _ACC_FIRST)) else typed


def not_home_after_all(r):
    """One word in the name ("Bottle Green", "Pen Kalamkari", "Cream", "Brass", "Coffee") never hides a product by itself (Garima, 25 Dec).
    The brand's own type or a sure photo saying clothing, fabric, footwear, jewellery, bag or accessory puts it there."""
    title, ptype = r.get("title") or "", r.get("product_type") or ""
    if not (_HOME.search(title) or _FOOD.search(title)) or _type_is_home(ptype) or _HOME_ITEM.search(f"{title} {ptype}") \
            or _BABY_CARE.search(f"{title} {ptype}") or _NONSALE.search(title) or _SERVICE_TYPE.search(ptype) or not_a_product(title, ptype):
        return None
    desc = placed_from_description_or_photo({"desc_attrs": r.get("desc_attrs")})
    res = _PHOTO.get(_img_key(r.get("image") or ""))
    if res and res[0] == "Home":
        return None
    typed = _what(ptype)
    if typed and typed != "Home & gifts":
        return typed
    if res and res[1] >= 0.9 and res[0] in _PHOTO_ITEM:
        return _PHOTO_ITEM[res[0]]
    return desc if desc and _TEXTILE.search(ptype) else None


def place_other(r):
    title, ptype = r.get("title") or "", r.get("product_type") or ""
    for text in (title, ptype):
        for rx, cat in _OTHER_RULES:
            if rx.search(text):
                return cat
    if ptype.strip().lower() != "add" and _PHOTO:  # "Vneck Dalim Jamdani Set": no garment word, so the likelier photo label places it
        res = _PHOTO.get(_img_key(r.get("image") or ""))
        if res and res[1] >= 0.5 and res[0] in _PHOTO_CAT and res[0] != "Footwear" and not _HOME.search(f"{title} {ptype}") and not re.search(
                r"\b(fall|pico|payment|voucher|appointment|accessory|art\s+prints?|wood|bath\s?mats?|mats?|mirrors?)\b", f"{title} {ptype}", re.I):
            return _PHOTO_CAT[res[0]]
    # Designers name pieces "The Noor Set", "Look 14" or after the celebrity who wore them: show those, never hide them
    if r.get("source") in LUXE_SOURCES and r.get("price") and not re.search(
            r"\b(payment|appointment|voucher|gift\s?cards?|customi[sz]ation|alterations?)\b", title, re.I):
        return "Kurta sets" if re.search(r"\bsets?\b", title, re.I) else "Other"
    return "Home & gifts"


# ---------------------------------------------------------------------------
# UNSTITCHED (Garima, 25 Dec): unstitched suits and dress material are their own category, not Kurta sets.
# Semi-stitched styles stay where they are (Stitching filter).
# ---------------------------------------------------------------------------
# 25 Dec: shown together with loose fabric as one category; `utype` (the "Type" filter) keeps the two apart.
UNSTITCHED = "Unstitched suits"
FABRIC_CAT = "Fabrics & unstitched suits"
_UNST = _R(r"(?<!semi\s)(?<!semi-)\bun[\s-]?stitch\w*(?!\s+blouse)|\b(dress|suit|salwar|kurt[ai]|chudidar|churidar)\s?materials?\b|\bready\s?to\s?stitch\b")
_SEMI = _R(r"\bsemi[\s-]*(un)?stitch")


def is_unstitched(r):
    if r["category"] not in ("Kurta sets", "Kurtas", "Co-ord sets", "Dresses"):
        return False
    title, ptype = r.get("title") or "", r.get("product_type") or ""
    if _UNST.search(title):
        return True
    if (r.get("sizes_all") or "").replace("Free size", "").strip(" |,") or _SEMI.search(f"{title} {ptype}"):
        return False  # sold in S/M/L = stitched, whatever the brand's type says
    return bool(_UNST.search(ptype) or (_UNST.search(r.get("tags") or "") and not _SEMI.search(r.get("tags") or "")))


# ---------------------------------------------------------------------------
# GENDER (25 Dec): men's and kids' styles are kept and filed under their garment category
# with gender Men / Kids; everything else is Women. The rules that used to hide them now decide this.
# ---------------------------------------------------------------------------
_MEN_SPECIAL = [   # first match wins
    (_R(r"\bsherwanis?\b|\bachkans?\b|\bband\s?h?galas?\b|\bjodhpuri\b"), "Jackets & overlays"),
    # "Kurta Set With Nehru Jacket", "Kurta and Bundi Set": the outfit, not the jacket
    (_R(r"\bkurta\s?(pyjama|pajama|payjama)s?\b|\bpathani\b|\bkurta\s?(set|&|and)\b|"
        r"\bkurtas?\b.*(?<!&\s)\b(sets?|pyjamas?|pajamas?|pants?|trousers?|churidars?|dhotis?|salwars?|nehru|bund[iy]|waist\s?coat|jacket)\b"), "Kurta sets"),
    (_R(r"\bnehru\s+jackets?\b|\bwaist\s?coats?\b|\bbund[iy]\b"), "Jackets & overlays"),
    (_R(r"\bdhotis?\b.*(\bangavasth?i?rams?\b|\bkanduvas?\b|\b\d+\s?x\s?\d)|\bangavasth?i?rams?\b|\bkanduvas?\b"), "Pants"),
    (_R(r"^(?!.*\bkurtas?\b).*\bindo[- ]?western\b"), "Kurta sets"),
    (_R(r"\bturbans?\b|\bpagri\b|\bpagdi\b|\bsafa\b|\bdastar\b|\bpatkas?\b|\bparnas?\b|\bdumall?as?\b|\bkirpans?\b|\bgatra\b|\b(neck\s?)?ties?\b|\bcuff\s?links?\b|\bpocket\s?squares?\b"), "Accessories"),
]


def garment_for(r):
    """Garment category for a men's / kids' style (title first, then the brand's type and tags)."""
    head = f"{r.get('title') or ''} {r.get('product_type') or ''}"
    if _BABY_CARE.search(head) or not_a_product(r.get("title"), r.get("product_type")):
        return "Home & gifts"
    if re.search(r"\b(dupattas?|stoles?|shawls?)\s+for\s+", head, re.I):
        return "Dupattas"  # "Men's Silk Dupatta for Kurta/Sherwani/Achkan"
    if re.search(r"\btuxedos?\b", head, re.I):
        return "Jackets & overlays"  # with the sherwanis and bandhgalas
    if re.search(r"\b(night|sleep|lounge)\s?wear\b|\bnight\s?suits?\b", head, re.I):
        return "Nightwear & loungewear"
    plain = _NOT_NECKTIE.sub(" ", _no_name_words(head))
    for rx, cat in _MEN_SPECIAL:
        if rx.search(plain) and not (cat == "Accessories" and _names_garment(re.sub(r"(?i)\bfabric\b", " ", r.get("product_type") or ""))):
            return cat
    for text in (r.get("title"), r.get("product_type"), r.get("tags")):
        cat = _what(re.sub(r"(?i)\b(kids?|boys?|girls?|men'?s|mens|gents|baby|infants?|toddlers?)\b", " ", text or ""))
        if cat in EXCLUDED_CATEGORIES:
            return cat
        if cat:
            return cat
    return "Other"


_PHOTO_FIX = None


def _photo_fix():
    """data/photo_fix.json from photo_train.py: {product url: category}."""
    global _PHOTO_FIX
    if _PHOTO_FIX is None:
        try:
            with open("data/photo_fix.json", encoding="utf-8") as fh:
                _PHOTO_FIX = json.load(fh)
        except (OSError, ValueError):
            _PHOTO_FIX = {}
    return _PHOTO_FIX


def set_gender(r):
    if _COUPLE.search(r.get("title") or "") or _COUPLE_TYPE.search(r.get("product_type") or ""):
        r["gender"] = "Women|Men"
        if r["category"] in ("Menswear", "Kidswear"):
            r["category"] = garment_for(r)
    elif r["category"] in ("Menswear", "Kidswear"):
        r["gender"] = "Men" if r["category"] == "Menswear" else "Kids"
        r["category"] = garment_for(r)
    else:
        r["gender"] = "Women"


# Worn by men whoever sells them, even when the brand never writes "men" (Garima, 25 Dec: men's accessories were missing)
_MENS_ITEM = _R(r"\b(pocket[\s-]?squares?|cuff\s?links?|neck[\s-]?ties?|ascots?|cravats?|pagris?|pagdis?|sherwani\s+buttons?)\b")


def widen_gender(r):
    """Unisex products show under Women and Men; ties, pocket squares, cufflinks and turbans show under Men."""
    if r["gender"] in ("Kids", "Women|Men"):
        return
    head = f"{r.get('title') or ''} {r.get('product_type') or ''}"
    if r["gender"] == "Women" and r["category"] == "Accessories" and _MENS_ITEM.search(head):
        r["gender"] = "Men"
    elif re.search(r"\bunisex\b", f"{head} {(r.get('tags') or '').replace('_', ' ')}", re.I) and not _WOMENS_GARMENT.search(head):
        r["gender"] = "Women|Men"
    elif r["gender"] == "Women" and r["category"] in ("Accessories", "Bags", "Footwear", "Jewellery") and re.search(
            r"(?<!wo)men'?s?[\s_]?accessories|\bkara\b|\bkangh?a\b", f"{r.get('tags') or ''} {head}", re.I):
        r["gender"] = "Women|Men"


# Shops whose own sections are clearer than their product names ("Tie Product ID: 132", "Kara Product ID-114"):
# section -> (category, gender). First match wins; sections not listed go by the normal rules. Hand fixes still win.
_SECTIONS = {"Sikh Accessories": [(_R(a), c, g) for a, c, g in [
    # not clothes or accessories: prayer items, food, kitchen, beard care, underwear, blades and combat sticks
    (r"kirpan|gatra|gatka|rumala|pleasantino|utensils|shahi chithi|chaur|chabba|hazooria|wedding (thali|kauli|garvi|glass|chowki)|masale|"
     r"dry fruit|papad|pickles|snacks|sweet box|golden temple|gutka|nishan sahib|beard|kachera|simrana|surmedani|^general$", "Home & gifts", "Women"),
    (r"turban|malmal f74|patka|parna|dumala|fift[iy]|thatha|baaj|stocking cap|combo packs|kalgi|sehra|brooches for men|^ties$|cravats", "Accessories", "Men"),
    (r"wedding brooches|^kanga$", "Accessories", "Women|Men"),
    (r"chura cover", "Accessories", "Women"),
    (r"^kara$|wedding gaana", "Jewellery", "Women|Men"),
    (r"kaintha|groom mala|milni mala", "Jewellery", "Men"),
    (r"pashmina shawls", "Dupattas", "Women|Men"),
    (r"nihang chola", "Kurtas", "Men"),
    (r"kurta pajama", "Kurta sets", "Men"),
    (r"^short kurta$", "Kurtas", "Men"),
    (r"^hoodies$", "Unstitched suits", "Women"),   # filed there by the shop: ladies' suit and kurti material
]]}


def by_section(r):
    """Category and gender from the shop's own section, for shops in _SECTIONS."""
    title, section = r.get("title") or "", r.get("product_type") or ""
    if r.get("source") in _SECTIONS and re.search(r"\bpalki\b", title, re.I):
        section = "General"   # garlands for the palki: a prayer item
    for rx, cat, gender in _SECTIONS.get(r.get("source"), ()):
        if not rx.search(section):
            continue
        if re.search(r"\btest+\b", title, re.I) or not r.get("price"):
            cat = "Home & gifts"
        if cat == "Kurtas" and re.search(r"\bwith\b.*\bpa(j|y)am", title, re.I):
            cat = "Kurta sets"
        men, women = (re.search(w, title, re.I) for w in (r"(?<![a-z])(men|men['\u2019]?s|gents)\b", r"\b(women|ladies)\b"))
        if re.search(r"\b(kids?|baby(?!\s+(pink|blue)))\b", f"{title} {section}", re.I):
            gender = "Kids"
        elif women and not men:
            gender = "Women"
        elif men and not women:
            gender = "Men"
        r["category"], r["gender"] = cat, gender
        return True
    return False


_MEN_BRANDS = set()
_KID_BRANDS = set()
BRAND_LINES = "data/brand_lines.json"


MRP_MAX_TIMES = 10


def settle(r):
    """Final category, gender and price of one product. False = not shown on the site."""
    ov, title = category_override(r.get("url")), r.get("title") or ""
    kids = r["category"] == "Kidswear"
    womens = bool(_WOMENS_GARMENT.search(title))   # a saree, gown or kurti is never menswear on a tag or photo alone
    if ov:
        r["category"] = ov
    elif not womens and not kids and tagged_menswear(r.get("tags"), r.get("product_type"), r.get("title")):
        r["category"] = "Menswear"
    elif tagged_kidswear(r.get("tags"), r.get("sizes_all"), r.get("title")):
        r["category"] = "Kidswear"
    elif not womens and not kids and photo_shows_man(r):   # "Kids" in the name beats a photo that looks like a man
        r["category"] = "Menswear"
    elif photo_shows_child(r):
        r["category"] = "Kidswear"
    elif r["category"] == "Other":
        r["category"] = placed_from_description_or_photo(r) or "Other"
    if not ov and r["source"] == "Shrus" and r["category"] == "Pants" and re.search(r"\bsalwar\b", r.get("title") or "", re.I):
        r["category"] = "Kurta sets"  # Shrus calls its salwar suits "Salwar"
    if not ov and r.get("url") in _photo_fix():
        r["category"] = _PHOTO_FIX[r["url"]]  # trained photo, only for pairs where it beat the title rules
    set_gender(r)
    if r["category"] == "Other" and r["gender"] != "Women":
        r["category"] = placed_from_description_or_photo(r) or "Other"
    if not ov:
        r["category"] = item_from_type_or_photo(r) or photo_says_not_clothes(r) or r["category"]
        r["category"] = type_beats_word(r) or r["category"]
        if r["category"] == "Other":
            r["category"] = place_other(r)
        if r["category"] == "Accessories":
            r["category"] = accessory_is_clothing(r) or r["category"]
        if is_unstitched(r):
            r["category"] = UNSTITCHED
        if (_SWIM.search(f"{title} {r.get('product_type') or ''}") or re.search(r"\bactive\s?wear\b", title, re.I)) \
                and r["category"] not in ("Innerwear", "Bags", "Accessories", "Footwear", "Jewellery"):
            r["category"] = "Other"  # all swimwear and activewear together, also "Swimsuit With Skirt"
    if r["category"] in ("Bags", "Jewellery") and not ov and _MENS_ITEM.search(title):
        r["category"] = "Accessories"   # cufflinks and pocket squares, with the ties
    if r["category"] == "Jewellery" and not ov:
        ptype = r.get("product_type") or ""
        if not _JEWEL_ITEM.search(title) and (_FOOTWEAR.search(ptype) or re.search(r"\b(flats?|slid(e|er)s?|wedges?)\b", ptype, re.I)):
            r["category"] = "Footwear"      # "Gold Studded Lace Wedge"
    if r["category"] == "Home & gifts" and not ov:
        r["category"] = not_home_after_all(r) or colour_not_home(r) or ("Other" if park_in_other(r) else r["category"])
    if ov or not by_section(r):
        widen_gender(r)
    r.pop("utype", None)
    if r["category"] in ("Fabrics", UNSTITCHED):
        r["utype"], r["category"] = r["category"], FABRIC_CAT
    # letter sizes worked out from a bust chart are wrong for shoes (38 is not "M") and men's trousers (32 is not "XXS")
    if r["category"] == "Footwear" or (r["category"] == "Pants" and r["gender"] == "Men"
                                       and (r.get("sizes_num") or (r.get("sizes_num") is None and "XXS" in (r.get("sizes_all") or "")))):
        r["sizes_available"] = r["sizes_all"] = ""
    if (r.get("mrp") or 0) > MRP_MAX_TIMES * (r.get("price") or 0):   # typing mistakes: "Rs 1,949, was Rs 639,90,06,399"
        r["mrp"], r["discount_pct"] = r.get("price"), 0
    if r["category"] in EXCLUDED_CATEGORIES or r["source"] in REMOVED_SOURCES:
        return False
    if re.fullmatch(r"\W*add[- ]?ons?\W*", r.get("product_type") or "", re.I) and (r.get("price") or 0) < 2000 and not ov:
        return False  # "Fall n Pico", "Ready to Wear", "Tassels" sold as add-ons
    if r["source"] == "Nalli" and re.search(r"(?:^|\|)\s*International\s*(?:\||$)", r.get("tags") or "", re.I):
        return False  # stock of Nalli's London / Dallas shops: priced in dollars, it showed as "Rs 247" silk sarees
    keep = _SOURCE_KEEP.get(r["source"])
    if keep and not keep.search(f"{r.get('product_type') or ''} {r.get('title') or ''}"):
        return False
    return True


def write_out(rows, out):
    seen, uniq = set(), []
    _MEN_BRANDS.update(r.get("source") for r in rows
                       if tagged_menswear(r.get("tags"), r.get("product_type"), r.get("title")))
    _KID_BRANDS.update(r.get("source") for r in rows
                       if r.get("category") == "Kidswear" or tagged_kidswear(r.get("tags"), r.get("sizes_all"), r.get("title")))
    # remembered across runs
    try:
        with open(BRAND_LINES, encoding="utf-8") as fh:
            saved = json.load(fh)
        _MEN_BRANDS.update(saved.get("menswear", [])); _KID_BRANDS.update(saved.get("kidswear", []))
    except (OSError, ValueError):
        pass
    _MEN_BRANDS.discard(None); _KID_BRANDS.discard(None)
    with open(BRAND_LINES, "w", encoding="utf-8") as fh:
        json.dump({"_readme": "Brands that also sell menswear / kidswear: only these lose products on the photo check alone.",
                   "menswear": sorted(_MEN_BRANDS), "kidswear": sorted(_KID_BRANDS)}, fh, indent=1)
    hidden = []   # not on the site, but kept in the record: a rule fix can then bring them back without reading the brand again (25 Dec)
    for r in rows:  # never write the same product twice
        r.pop("hidden", None)
        show = settle(r)
        key = (r["source"], str(r["product_id"]))
        if key not in seen:
            seen.add(key)
            if not show:
                r["hidden"] = 1
            (uniq if show else hidden).append(r)
    rows = uniq
    order = {c: i for i, c in enumerate(CATEGORIES)}
    rows = sorted(rows, key=lambda r: (r["source"], order.get(r["category"], 99)))
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out + ".csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    # the scraper's own record, compressed (~12x smaller) so the repo stays small
    with gzip.open(out + ".json.gz", "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(rows + hidden, fh, ensure_ascii=False, separators=(",", ":"))
    luxe = [r for r in rows if is_luxe(r)]
    main = [r for r in rows if not is_luxe(r)] if LUXE_SEPARATE else rows
    write_site_data(luxe, LUXE_DATA)  # Luxe first: this call also writes docs/crafts.json, which must end up from the main list
    write_site_data(main, SITE_DATA)
    write_brand_data(rows)
    print(f"\n{len(rows)} products on the site, {len(hidden)} kept hidden -> {out}.json.gz / {out}.csv")
    for src in sorted({r["source"] for r in rows}):
        mine = [r for r in rows if r["source"] == src]
        cats = {}
        for r in mine:
            cats[r["category"]] = cats.get(r["category"], 0) + 1
        print(f"  {src}: {len(mine)}  (" + ", ".join(
            f"{c} {n}" for c, n in sorted(cats.items(), key=lambda x: order.get(x[0], 99))) + ")")


# ---------------------------------------------------------------------------
# Site data: a compact file the website loads (docs/products.json).
# Short format + lookup tables keeps it small; brands are interleaved so the
# default "Recommended" view mixes brands instead of showing one at a time.
# ---------------------------------------------------------------------------
def mixed_order(rows):
    by_src = {}
    for r in rows:
        by_src.setdefault(r["source"], []).append(r)
    for lst in by_src.values():  # in stock, newest, then biggest discount first
        lst.sort(key=lambda r: (not r.get("in_stock"), _neg_date(r.get("published_at")),
                                -(r.get("discount_pct") or 0)))
    queues = sorted(by_src.values(), key=len, reverse=True)
    out, i = [], 0
    while queues:
        nxt = []
        for q in queues:
            if i < len(q):
                out.append(q[i])
            if i + 1 < len(q):
                nxt.append(q)
        queues, i = nxt, i + 1
    return out


def _neg_date(d):
    # newest first: invert the ISO date string's characters for descending sort
    return "".join(chr(0x10FFFF - ord(c)) for c in (d or "")[:19]) if d else "\U0010ffff"


# ---------------------------------------------------------------------------
# Colour versions: many brands list each colour of one design as a separate
# product ("Gerua Sea Green Printed Kaftan", "Gerua Blue Printed Kaftan").
# Same brand + category + price + title apart from the colour = one card with
# colour dots. Big matches (generic titles like "Printed Cotton Kurta") are
# different designs, so they are left alone.
# ---------------------------------------------------------------------------
GROUP_MAX = 8
_SHADE_WORDS = ["light", "dark", "sea", "dusty", "deep", "pale", "bright", "hot", "baby", "royal",
                "powder", "bottle", "coloured", "colored", "colour", "color", "shade"]
_COLOUR_STRIP = re.compile(r"\b(?:" + "|".join(re.escape(w) for w in sorted(
    {w for ws in COLOUR_WORDS.values() for w in ws} | set(_SHADE_WORDS), key=len, reverse=True)) + r")\b", re.I)


def design_key(r):
    t = (r.get("title") or "").lower().replace(r["source"].lower(), " ")
    t = _COLOUR_STRIP.sub(" ", t)
    t = re.sub(r"[^a-z0-9]+", " ", t).strip()
    return (r["source"], r.get("category"), t, round(float(r["price"])))


def group_colours(rows):
    """[(primary, [other colour versions])] in the given order."""
    groups, order = {}, []
    for r in rows:
        k = design_key(r)
        if k not in groups:
            groups[k] = []
            order.append(k)
        groups[k].append(r)
    out = []
    for k in order:
        g = groups[k]
        if len(g) == 1 or len(g) > GROUP_MAX or not k[2]:
            out += [(r, []) for r in g]
        else:
            g = sorted(g, key=lambda r: not r.get("in_stock"))  # in-stock version shown first
            out.append((g[0], g[1:]))
    return out


FIRST_PART = 1500
SITE_DATA = "docs/products.json"   # what the website loads
LUXE_DATA = "docs/luxe.json"       # 25 Dec: Luxe section, same format as products.json
# Luxe = a designer label below, or a product priced at/above its category's floor in LUXE_MIN_PRICE.
LUXE_SOURCES = {
    "Manish Malhotra", "Tarun Tahiliani", "Rahul Mishra", "Raw Mango", "Ridhi Mehra",
    "Papa Don't Preach", "Sheetal Batra",
    "Amit Aggarwal", "Dhruv Kapoor", "JADE by Monica and Karishma", "Jayanti Reddy", "Kresha Bajaj",
    "Mishru", "Nikasha", "Payal Singhal", "Rimzim Dadu", "Rohit Bal", "Seema Gujral",
    "Shantanu & Nikhil", "Torani", "Varun Bahl", "Itrh", "Aisha Rao", "Punit Balana", "Gaurav Gupta",
}
# Garima, 25 Dec: price floors per category; every other category gets into Luxe by label only.
LUXE_MIN_PRICE = {"Kurtas": 25000, "Kurta sets": 25000, "Fabrics & unstitched suits": 25000, "Sarees": 100000, "Lehengas": 300000}
# Garima: Luxe products show ONLY in the Luxe section. Keep False until chat A's Luxe page
# is live (else designer pieces vanish from the site with nowhere to show); then set True.
LUXE_SEPARATE = True


def is_luxe(r):
    if r.get("source") in LUXE_SOURCES:
        return True
    floor = None if r.get("utype") == "Fabrics" else LUXE_MIN_PRICE.get(r.get("category"))
    return floor is not None and (r.get("price") or 0) >= floor



def write_site_data(rows, path):
    sources, src_ix = [], {}
    for r in rows:
        if r["source"] not in src_ix:
            src_ix[r["source"]] = len(sources)
            base = re.match(r"https?://[^/]+", r["url"] or "")
            sources.append({"n": r["source"], "b": base.group(0) if base else ""})
    cats = [c for c in CATEGORIES if c not in EXCLUDED_CATEGORIES] + sorted({r["category"] for r in rows} - set(CATEGORIES))
    cat_ix = {c: i for i, c in enumerate(cats)}
    colours = list(COLOUR_WORDS) + ["Other"]
    col_ix = {c: i for i, c in enumerate(colours)}
    attrs, attr_ix = [], {}
    products = []
    for r, others in group_colours(  # Other (home goods) after the clothes, so "all styles" opens with clothes
            mixed_order([r for r in rows if r.get("price") and r["category"] != "Other"]) + mixed_order([r for r in rows if r.get("price") and r["category"] == "Other"])):
        si = src_ix[r["source"]]
        base = sources[si]["b"]
        url = r["url"] or ""
        if base and url.startswith(base):
            url = url[len(base):]  # store the path only
        img = re.sub(r"^https?:", "", r.get("image") or "")
        img = re.sub(r"[?&]v=\d+$", "", img)  # cache-buster not needed
        mask = 0
        for z in (r.get("sizes_available") or "").split("|"):
            if z in SIZE_ORDER:
                mask |= 1 << SIZE_ORDER.index(z)
        price = round(float(r["price"]))
        mrp = round(float(r.get("mrp") or price))
        ai = []
        r["_attrs"] = product_attrs(r)   # kept for write_brand_data
        for a in r["_attrs"]:
            if a not in attr_ix:
                attr_ix[a] = len(attrs)
                attrs.append(a)
            ai.append(attr_ix[a])
        # other colour versions: [colour, url path, image, in stock]
        vs = []
        for o in others:
            ou = o["url"] or ""
            if base and ou.startswith(base):
                ou = ou[len(base):]
            oi = re.sub(r"[?&]v=\d+$", "", re.sub(r"^https?:", "", o.get("image") or ""))
            vs.append([col_ix.get(o.get("colour") or "Other", len(colours) - 1), ou, oi, 1 if o.get("in_stock") else 0])
            for z in (o.get("sizes_available") or "").split("|"):
                if z in SIZE_ORDER:
                    mask |= 1 << SIZE_ORDER.index(z)
        stock = 1 if r.get("in_stock") or any(v[3] for v in vs) else 0
        products.append([si, cat_ix.get(r["category"], len(cats) - 1), html.unescape(r["title"]), url, price,  # some stores send "&amp;"
                         mrp if mrp > price else 0, col_ix.get(r.get("colour") or "Other", len(colours) - 1),
                         mask, stock, img, ai, vs])
    data = {"v": 2, "updated": now(), "sources": sources, "cats": cats, "colours": colours,
            "sizes": SIZE_ORDER, "attrs": attrs, "attr_labels": dict(ATTR_LABELS, craft="Craft"),
            "attr_order": dict({g: [v for v, _ in rules]
                                for g, rules in ATTR_RULES.items()}, craft=CRAFT_ORDER),
            "groups_for": GROUPS_FOR,
            "fields": ["source", "cat", "title", "url", "price", "mrp", "colour", "sizes", "stock", "image", "attrs", "colour_versions"],
            "p": products}
    data["total"] = len(products)
    data["listings"] = len(products) + sum(len(p[11]) for p in products)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
    # first part: the top of the brand-mixed list, so the page shows products instantly
    first = dict(data, p=products[:FIRST_PART], part="first")
    with open(path.replace(".json", "-first.json"), "w", encoding="utf-8") as fh:
        json.dump(first, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"site data: {len(products)} cards ({data['listings']} listings, colour versions grouped) -> {path} (+ first {min(FIRST_PART, len(products))} in a quick-load file)")
    write_craft_data(products, attrs, os.path.join(os.path.dirname(path), "crafts.json"))


def write_craft_data(products, attrs, path):
    """Craft pages: id, name, family, write-up, sources and in-stock count (docs/crafts.json)."""
    info = {k: v for k, v in _load_json(CRAFT_INFO_FILE, {}).items() if not k.startswith("_")}
    ix = {a[len("craft:"):]: i for i, a in enumerate(attrs) if a.startswith("craft:")}
    count = {n: 0 for n in CRAFT_NAME.values()}
    for p in products:
        if p[8]:
            for n, i in ix.items():
                if i in p[10]:
                    count[n] += 1
    family = {i: f for i, _, f, _ in CRAFT_RULES}
    out = []
    for cid, name in CRAFT_NAME.items():
        e = info.get(cid, {})
        out.append({"id": cid, "name": name, "family": family.get(cid, "Other"), "bucket": cid not in family,
                    "region": e.get("region", ""), "blurb": e.get("blurb", ""), "sources": e.get("sources", []),
                    "in_stock": count.get(name, 0)})
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"updated": now(), "min_styles": 20, "crafts": out}, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"craft data: {sum(1 for c in out if not c['bucket'] and c['in_stock'] >= 20)} craft pages -> {path}")


CRAFTS = {"Chikankari", "Gota patti", "Zari & zardozi", "Mirror work", "Thread & resham", "Sequins",
          "Cutwork & applique", "Hand block print", "Ajrakh", "Bandhani & leheriya", "Tie-dye & shibori",
          "Ikat", "Hand painted", "Woven & jacquard"}
STORIES_FILE = "data/brand_stories.json"   # short brand stories, written from each brand's own site


def slugify(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


STALE_DAYS = 7


def write_brand_data(rows, path="docs/brands.json"):
    """Per-brand facts for the home page and brand directory."""
    def load(p):
        try:
            with open(p, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {}
    info, stories = load(BRANDS_FILE), load(STORIES_FILE)
    stale_before = datetime.fromtimestamp(time.time() - STALE_DAYS * 86400, timezone.utc).date().isoformat()
    by = {}
    for r in rows:
        by.setdefault(r["source"], []).append(r)
    out = []
    for name, rs in by.items():
        live = [r for r in rs if r.get("in_stock") and r.get("price")] or [r for r in rs if r.get("price")]
        prices = sorted(float(r["price"]) for r in live)
        cats, crafts = {}, {}
        for r in live:
            cats[r["category"]] = cats.get(r["category"], 0) + 1
            for a in r.get("_attrs") or product_attrs(r):
                g, v = a.split(":", 1)
                if g != "craft" and v in CRAFTS:
                    crafts[v] = crafts.get(v, 0) + 1
        imgs, seen_cat = [], set()
        for r in sorted(live, key=lambda r: _neg_date(r.get("published_at"))):
            if r.get("image") and r["category"] not in seen_cat and len(imgs) < 4:
                imgs.append(re.sub(r"^https?:", "", r["image"]))
                seen_cat.add(r["category"])
        # brand not refreshed for a week (site blocked or changed): the card says when its price was last checked
        checked = max((r.get("scraped_at") or "" for r in rs), default="")[:10]
        old = checked if checked and checked < stale_before else ""
        i, st = info.get(name, {}), stories.get(name, {})
        base = re.match(r"https?://[^/]+", rs[0].get("url") or "")
        out.append({
            "n": name, "slug": slugify(name), "site": i.get("base") or (base.group(0) if base else ""),
            **({"old": old} if old else {}), **({"lx": 1} if LUXE_SEPARATE and name in LUXE_SOURCES else {}), "styles": len(rs), "in_stock": sum(1 for r in rs if r.get("in_stock")),
            "price_min": round(prices[0]) if prices else None,
            "price_med": round(prices[len(prices) // 2]) if prices else None,
            "price_max": round(prices[-1]) if prices else None,
            "cats": [c for c, _ in sorted(cats.items(), key=lambda x: -x[1])[:5]],
            "crafts": [c for c, n in sorted(crafts.items(), key=lambda x: -x[1]) if n >= 5][:5],
            "images": imgs, "logo": i.get("logo", ""), "instagram": i.get("instagram", ""),
            "story": st.get("story", ""), "founders": st.get("founders", ""), "founded": st.get("founded", ""),
            "based": st.get("based", ""), "story_source": st.get("source", ""),
        })
    out.sort(key=lambda b: b["n"].lower())
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"updated": now(), "brands": out}, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"brand data: {len(out)} brands -> {path}")


def load_previous(out):
    """Last run's record. Older versions kept it uncompressed in docs/."""
    for path in (out + ".json.gz", out + ".json", "docs/listings.json"):
        try:
            if path.endswith(".gz"):
                with gzip.open(path, "rt", encoding="utf-8") as fh:
                    return json.load(fh)
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            continue
    return []


def renormalise(rows):
    """Re-apply category + colour rules to already-scraped rows."""
    seen, outr = set(), []
    for r in rows:
        key = (r["source"], str(r["product_id"]))
        if key in seen:  # old files could hold one product under 2 categories
            continue
        seen.add(key)
        raw = r.get("colour_raw")
        if raw is None:
            raw = r.get("colour", "")
        r["colour_raw"] = raw
        r["colour"] = colour_for(raw.split("|")[0] if raw else "", r["title"])
        for k in ("sizes_available", "sizes_all"):
            r[k] = "|".join(normalise_sizes((r.get(k) or "").split("|")))
        ptype = r.get("product_type", "")
        if r["source"] == "Zlaata":
            if not ptype:
                m = ZLAATA_LINK.search(urlparse(r["url"]).path)
                ptype = m.group(1) if m else ""
            r["product_type"] = ptype
            r["category"] = classify(r["title"], hint=ZLAATA_CATEGORY.get(ptype))
        else:
            r["product_type"] = ptype
            r["category"] = classify(r["title"], ptype, r.get("tags", "").replace("|", " "), sizes=r["sizes_all"])
        outr.append(r)
    return outr


# ---------------------------------------------------------------------------
# Brand info for the brands page: description, logo, Instagram and the text
# of the brand's own About / Our story page. Refreshed weekly, not every run.
# ---------------------------------------------------------------------------
BRANDS_FILE = "data/brands.json"
BRAND_INFO_DAYS = 7
_ABOUT_WORDS = re.compile(r"about|our[- ]?story|story|founder|journey|who[- ]we[- ]are|our[- ]brand|legacy|heritage|philosophy", re.I)
_ABOUT_SKIP = re.compile(r"privacy|terms|policy|shipping|return|refund|faq|contact|track|career|size[- ]?chart|store[- ]locat|blog|news", re.I)
_ABOUT_GUESSES = ["/pages/about-us", "/pages/about", "/pages/our-story", "/pages/story", "/about-us", "/about"]


def _page_text(html):
    soup = BeautifulSoup(html, "html.parser")
    for t in soup(["script", "style", "noscript", "header", "footer", "nav", "form", "svg", "iframe"]):
        t.decompose()
    main = soup.find("main") or soup.find(id=re.compile("MainContent|main", re.I)) or soup.body or soup
    text = re.sub(r"\s+", " ", main.get_text(" ", strip=True))
    return text[:6000]


def _meta(soup, *names):
    for n in names:
        m = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n})
        if m and m.get("content"):
            return m["content"].strip()
    return ""


def brand_info(f, base):
    home = f.get(base + "/").text
    soup = BeautifulSoup(home, "html.parser")
    info = {"base": base, "fetched_at": now(),
            "site_title": (soup.title.get_text(strip=True) if soup.title else "")[:200],
            "description": _meta(soup, "og:description", "description")[:600],
            "image": _meta(soup, "og:image", "og:image:secure_url"),
            "logo": "", "instagram": "", "about_url": "", "about_text": ""}
    # 1) the logo shown in the site header, 2) the logo in the page's structured data
    img = soup.select_one(".header__heading-logo, header a[href='/'] img, header img[class*=logo i], "
                          "img[class*=logo i], img[alt*=logo i], header img")
    if img:
        src = img.get("src") or img.get("data-src") or (img.get("srcset") or "").split(" ")[0]
        if src and not src.startswith("data:"):
            info["logo"] = urljoin(base + "/", src)
    if not info["logo"]:
        for tag in soup.find_all("script", type="application/ld+json"):
            try:
                d = json.loads(tag.string or "")
            except ValueError:
                continue
            for item in d if isinstance(d, list) else [d]:
                if isinstance(item, dict) and isinstance(item.get("logo"), (str, dict)):
                    lg = item["logo"]
                    info["logo"] = lg if isinstance(lg, str) else lg.get("url", "")
                    break
            if info["logo"]:
                break
    ig = soup.find("a", href=re.compile(r"instagram\.com/[^/?#]+", re.I))
    if ig:
        info["instagram"] = ig["href"].split("?")[0]
    # the brand's own About / Story page
    cands = []
    for a in soup.find_all("a", href=True):
        href, label = a["href"], a.get_text(" ", strip=True)
        full = urljoin(base + "/", href)
        if urlparse(full).netloc != urlparse(base).netloc or _ABOUT_SKIP.search(href):
            continue
        if _ABOUT_WORDS.search(href) or _ABOUT_WORDS.search(label):
            if full not in cands:
                cands.append(full)
    cands += [base + g for g in _ABOUT_GUESSES if base + g not in cands]
    texts, guesses = [], {base + g for g in _ABOUT_GUESSES}
    for url in cands[:6]:
        if texts and url in guesses:
            break
        try:
            t = _page_text(f.get(url).text)
        except Exception:
            continue
        if len(t) > 300:
            info["about_url"] = info["about_url"] or url
            texts.append(t)
            if len(texts) == 2:
                break
    info["about_text"] = " ||| ".join(texts)[:9000]
    return info


def update_brand_info(f):
    try:
        with open(BRANDS_FILE, encoding="utf-8") as fh:
            brands = json.load(fh)
    except (OSError, ValueError):
        brands = {}
    cutoff = time.time() - BRAND_INFO_DAYS * 86400
    print("\n[brand info]")
    for cfg in SOURCES:
        name = cfg["source"]
        base = (cfg.get("base") or "https://www.zlaata.com").rstrip("/")
        old = brands.get(name) or {}
        try:
            fresh = datetime.fromisoformat(old.get("fetched_at", "")).timestamp() > cutoff
        except ValueError:
            fresh = False
        if fresh and old.get("base") == base:
            continue
        try:
            brands[name] = brand_info(f, base)
            print(f"  {name}: about page {'found' if brands[name]['about_text'] else 'not found'}")
        except Exception as e:
            print(f"  {name}: FAILED {e}", file=sys.stderr)
    os.makedirs(os.path.dirname(BRANDS_FILE), exist_ok=True)
    with open(BRANDS_FILE, "w", encoding="utf-8") as fh:
        json.dump(brands, fh, ensure_ascii=False, indent=1, sort_keys=True)


def probe(urls):
    """Which platform each site runs on (no scraping): python scraper.py --probe URL ...
    Loads the homepage first (following redirects to the real address), then tries both
    product feeds there and prints every attempt's result in full."""
    f = Fetcher()
    signs = (("shopify", r"cdn\.shopify\.com|Shopify\.shop"), ("woocommerce", r"woocommerce|wp-content"),
             ("magento", r"Magento|mage/cookies|static/version"), ("salesforce", r"demandware"),
             ("nextjs", r"__NEXT_DATA__|/_next/"), ("bot-wall", r"cf-chl|challenge-platform|Just a moment|captcha"))
    for u in urls:
        base = u.strip().strip("/")
        if not base.startswith("http"):
            base = "https://" + base
        base = re.match(r"https?://[^/]+", base).group(0)
        origin, home = base, ""
        try:
            r = f.get(base + "/")
            origin = re.match(r"https?://[^/]+", r.url).group(0)
            found = [k for k, rx in signs if re.search(rx, r.text[:400000], re.I)]
            home = f"home {r.status_code}, signs: {', '.join(found) or 'none'}"
        except Exception as e:
            home = f"home failed: {str(e)[:160]}"
        out = []
        verdict = "NO FEED"
        for kind, path, key in (("shopify", "/products.json?limit=3", "products"),
                                ("woocommerce", "/wp-json/wc/store/v1/products?per_page=3", None)):
            try:
                r = f.get(origin + path)
                d = r.json()
                items = d.get(key) if key and isinstance(d, dict) else d
                if isinstance(items, list) and items:
                    p = items[0]
                    price = (p.get("variants") or [{}])[0].get("price") if kind == "shopify" else (p.get("prices") or {}).get("price")
                    out.append(f"{kind} OK e.g. {(p.get('title') or p.get('name') or '')[:40]!r} price={price}")
                    verdict = f"{kind.upper()} OK"
                    break
                out.append(f"{kind}: empty")
            except Exception as e:
                out.append(f"{kind}: {str(e)[:160]}")
        moved = f" (moved to {origin})" if origin != base else ""
        print(f"PROBE {base}{moved} -> {verdict} | {home} | " + " | ".join(out))


def main():
    sys.stdout.reconfigure(line_buffering=True)  # show progress live in the GitHub log
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/listings",
                    help="record path without extension (default data/listings)")
    ap.add_argument("--probe", nargs="+", help="only check which platform these sites use")
    ap.add_argument("--renormalise", action="store_true",
                    help="don't scrape; re-apply category + colour rules to the existing file")
    ap.add_argument("--brands", default="", help='refresh only these brands, separated by commas ("Fabindia, Tjori"); the rest keep their saved products')
    args = ap.parse_args()
    only = {b.strip().lower() for b in args.brands.split(",") if b.strip()}
    unknown = only - {c["source"].lower() for c in SOURCES}
    if unknown:
        sys.exit("unknown brand names: " + ", ".join(sorted(unknown)))
    if args.probe:
        probe(args.probe)
        return
    previous = load_previous(args.out)

    if args.renormalise:
        if not previous:   # never publish an empty site
            sys.exit(f"no saved product record at {args.out}.json.gz (see HANDOFF.md: Saved product record)")
        write_out(renormalise(previous), args.out)
        return

    # 25 Dec: brands are scraped 8 at a time (each with its own Fetcher, so the
    # 1.5s pause between requests to the same site stays). One at a time took ~2.5h.
    def scrape_one(cfg):
        if only and cfg["source"].lower() not in only:
            return renormalise([r for r in previous if r["source"] == cfg["source"]]), False
        fx = Fetcher()
        got, log = [], [f"[{cfg['source']}]"]
        try:
            if cfg["type"] == "shopify":
                got = scrape_shopify(fx, cfg)
            elif cfg["type"] == "zlaata":
                got = scrape_zlaata(fx, cfg)
            elif cfg["type"] == "woocommerce":
                got = scrape_woocommerce(fx, cfg)
        except Exception as e:  # keep going if one site fails
            log.append(f"  FAILED: {e}")
        prices = sorted(r["price"] for r in got if r.get("price"))
        if prices and prices[len(prices) // 2] < 300:
            # e.g. a store priced in US dollars: ₹45 would be wrong, so drop it
            log.append(f"  SKIPPED: median price {prices[len(prices) // 2]} looks like a non-rupee store")
            got = []
        failed_here = False
        if not got:
            # Site failed or returned nothing: keep its last good data
            # so the website never suddenly loses a whole brand.
            got = renormalise([r for r in previous if r["source"] == cfg["source"]])
            if got:
                log.append(f"  keeping {len(got)} products from the last good run")
            failed_here = True
        else:
            log.append(f"  {len(got)} products")
        print("\n".join(log))
        return got, failed_here

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(scrape_one, SOURCES))  # keeps SOURCES order
    rows, failed = [], []
    for cfg, (got, failed_here) in zip(SOURCES, results):
        rows += got
        if failed_here:
            failed.append(cfg["source"])
    f = Fetcher()

    if not rows:
        print("No products at all - not overwriting the output.", file=sys.stderr)
        sys.exit(1)
    write_out(rows, args.out)
    try:
        if not only:
            update_brand_info(f)
    except Exception as e:  # never let this break the product refresh
        print(f"brand info step failed: {e}", file=sys.stderr)
    if failed:
        print("\nWARNING - no fresh data for: " + ", ".join(failed), file=sys.stderr)


if __name__ == "__main__":
    main()
