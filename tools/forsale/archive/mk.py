"""mk.py - generator for ns_rules.json v2 (pattern -> provider, class, lp). Edit the rules list, then:
Usage: python3 mk.py > ns_rules.json   (bump "version" when rules change)
"""
import json
M,P,I,E,R="marketplace","parking","investor_portfolio","expired_pending_delete","registrar_default"
rules=[
# marketplaces / sale landers
("afternic.com","afternic",M),("namefind.com","namefind",M),("dan.com","dan",M),("undeveloped.com","dan",M),("verify.hn","dan",M),
("sedoparking.com","sedo",M),("sedo.com","sedo",M),("atom.com","atom",M),("squadhelp","atom",M),("eftydns.com","efty",M),("efty","efty",M),
("uniregistrymarket.link","uniregistry",M),("uniregistry","uniregistry",M),("hugedomainsdns.com","hugedomains",M),("hugedomains.com","hugedomains",M),
("buydomains.com","buydomains",M),("this-domain-for-sale.com","buydomains",M),("domainmarket.com","domainmarket",M),("domain-is-4-sale-at-domainmarket.com","domainmarket",M),
("brandbucket","brandbucket",M),("brandpa","brandpa",M),("brandsly.com","brandsly",M),("brandblazer.com","brandblazer",M),("domainnamesales.com","domainnamesales",M),
("ndsplitter.com","domainnamesales",M),("domainagents.com","domainagents",M),("dropcatch.com","dropcatch",M),("snapnames.com","snapnames",M),("namejet.com","namejet",M),
("juming.com","juming",M),("dn.com","dn_com",M),("4cun.com","4cun",M),("aftermarket.com","aftermarket",M),("thisdomain.forsale","thisdomain_forsale",M),
("salepage.com","salepage",M),("perfectdomain.com","perfectdomain",M),("greatestdomains.com","greatestdomains",M),("appraise.net","appraise",M),
("smartname.com","smartname",M),("voodoo.com","voodoo",M),("rookdns.com","rook",M),("rook.com","rook",M),("fabulous.com","fabulous",M),("escrow.com","escrow",M),
("epik.com","epik_dns",R),("sav.com","sav_dns",R),
# parking networks
("bodis.com","bodis",P),("parkingcrew.net","parkingcrew",P),("abovedomains.com","above",P),("above.com","above",P),("parklogic","parklogic",P),
("cashparking.com","godaddy_cashparking",P),("dsredirection.com","dsredirection",P),("ztomy.com","ztomy",P),("domainactive","domainactive",P),
("internettraffic.com","internettraffic",P),("parked.com","parked_com",P),("sslparking.com","sslparking",P),("fastpark.net","fastpark",P),
("dnparking.com","dnparking",P),("mxmpark.com","mxmpark",P),("parkingspa.com","parkingspa",P),("park-my-domain.net","parkmydomain",P),
("ooparked.com","ooparked",P),("mytrafficmanagement.com","mytrafficmanagement",P),("dns-parking.com","hostinger_parking",P),("trafficz","trafficz",P),
("namedrive","namedrive",P),("skenzo","skenzo",P),("domainsponsor","domainsponsor",P),("rookmedia","rook",P),
# investor portfolios (own NS; landers sell the name)
("venture.com","venture",I),("mailbank.com","mailbank",I),("digimedia.com","digimedia",I),("sawsells.com","sawsells",I),("brandipns.com","brandip",I),
("topdomainer.com","topdomainer",I),("namepros-dns","namepros_dns",I),("dnbiz.com","dnbiz",I),
# expiring
("pending-renewal-domain.com","pending_renewal",E),("pendingrenewaldeletion.com","pending_renewal",E),("renewyourname.net","pending_renewal",E),("domainrecover.com","domainrecover",E),
# registrar defaults (weak)
("domaincontrol.com","godaddy_dns",R),("namebrightdns.com","namebright_dns",R),("spaceship","spaceship_dns",R),("registrar-servers.com","namecheap_dns",R),
("name-services.com","enom_dns",R),("dnsowl.com","namesilo_dns",R),("dynadot.com","dynadot_dns",R),("dyna-ns.net","dynadot_dns",R),("porkbun.com","porkbun_dns",R),
("dnsnameservice.com","dnsnameservice_dns",R),("namestar.com","namestar_dns",R),("giantpanda.com","giantpanda_dns",R),("up99plus.com","up99plus_dns",R),
("hichina.com","aliyun_dns",R),("alidns.com","aliyun_dns",R),("ename.net","ename_dns",R),("22.cn","22cn_dns",R),("4.cn","4cn_dns",R),("xincache.com","xinnet_dns",R),
("35.net","35_dns",R),("worldnic.com","netsol_dns",R),("name.com","namecom_dns",R),("monikerdns.net","moniker_dns",R),("gname-dns.com","gname_dns",R),
("internic","internic_dns",R),
]
ON={"godaddy_dns","namebright_dns","spaceship_dns","epik_dns","enom_dns","porkbun_dns"}
LP={M:True,P:True,I:True,E:False,R:False}
json.dump({"version":2,"updated":"2026-10-25","note":"First matching rule over ns1..nsN wins for strong classes; registrar_default only if nothing stronger. lp=true => landing page checked.",
 "lp_enabled_registrar_defaults_sample_2026_10_25":sorted(ON),"rules":[{"pattern":a,"provider":b,"class":c,"lp":LP[c] or b in ON} for a,b,c in rules]},open("ns_rules.json","w"),indent=1)
print(len(rules))
