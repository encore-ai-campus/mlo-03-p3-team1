def recent_addresses(member):
    rows = member.rows("""SELECT recipient, postcode AS zip, street, detail
                          FROM orders WHERE user_id=:uid
                          ORDER BY order_id DESC LIMIT 20""")
    addresses, seen = [], set()
    for row in rows:
        key = tuple(row[field] or "" for field in ("recipient", "zip", "street", "detail"))
        if key not in seen and key[0] and key[1] and key[2]:
            seen.add(key)
            addresses.append(dict(zip(("recipient", "zip", "street", "detail"), key)))
        if len(addresses) == 3:
            break
    return addresses
