"""Reserve a dedicated address or an exact amount on a shared ERC20 address."""
import secrets
import time
import hashlib
import re
import sqlite3

import erc20_payment

TRC20_CONTRACT = 'TXLAQ63Xg1NAzckPwKHvzw7CSEmLMEqcdj'
DEDICATED_ADDRESS = 'dedicated_address'
SHARED_AMOUNT = 'shared_amount'
SHARED_OFFSET_MIN = 1_000
SHARED_OFFSET_MAX = 9_999
USDT_SCALE = 1_000_000
MAX_AMOUNT_UNITS = 100_000 * USDT_SCALE

_INVOICE_TABLE = """
CREATE TABLE IF NOT EXISTS {table} (
  id TEXT PRIMARY KEY, registration_id INTEGER NOT NULL UNIQUE,
  address TEXT NOT NULL, amount REAL NOT NULL, days INTEGER NOT NULL,
  created_at REAL NOT NULL, expires_at REAL NOT NULL,
  status TEXT NOT NULL DEFAULT 'PENDING', txid TEXT UNIQUE,
  user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
  payment_mode TEXT NOT NULL DEFAULT 'dedicated_address',
  shared_amount_units INTEGER,
  CHECK ((payment_mode = 'dedicated_address' AND shared_amount_units IS NULL)
      OR (payment_mode = 'shared_amount' AND typeof(shared_amount_units) = 'integer'
          AND shared_amount_units > 0 AND shared_amount_units <= 100000000000))
)"""
_NETWORK_TABLE = """
CREATE TABLE IF NOT EXISTS payment_invoice_networks (
  invoice_id TEXT PRIMARY KEY REFERENCES payment_invoices(id) ON DELETE RESTRICT,
  network TEXT NOT NULL CHECK(network IN ('TRC20','ERC20')),
  chain_id INTEGER, token_contract TEXT NOT NULL,
  token_decimals INTEGER NOT NULL CHECK(token_decimals=6),
  required_confirmations INTEGER, amount_units TEXT NOT NULL
)"""


def network_details(network):
    if network == 'ERC20':
        return {'network':'ERC20','chain_id':erc20_payment.CHAIN_ID,
                'token_contract':erc20_payment.USDT_CONTRACT,'token_decimals':6,
                'required_confirmations':erc20_payment.MIN_CONFIRMATIONS,
                'minimum_payment_usdt':15.0,'payment_asset':'USDT'}
    if network == 'TRC20':
        return {'network':'TRC20','chain_id':None,'token_contract':TRC20_CONTRACT,
                'token_decimals':6,'required_confirmations':None,
                'minimum_payment_usdt':1.0,'payment_asset':'USDT'}
    raise ValueError('invalid_payment_network')


def normalize_address(value, network):
    if not isinstance(value,str):raise ValueError('invalid_payment_address')
    value=value.strip()
    if network == 'ERC20':return erc20_payment.normalized_evm_address(value)
    if network != 'TRC20' or not re.fullmatch(r'T[1-9A-HJ-NP-Za-km-z]{33}',value):
        raise ValueError('invalid_payment_address')
    alphabet='123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'
    try:
        number=0
        for char in value:number=number*58+alphabet.index(char)
        raw=number.to_bytes(25,'big');payload,checksum=raw[:-4],raw[-4:]
        if payload[0]!=0x41 or hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]!=checksum:
            raise ValueError()
    except (ValueError,OverflowError):raise ValueError('invalid_payment_address') from None
    return value


def address_key(value):
    # EVM spelling is case-insensitive; Base58 Tron spelling is not.
    return value.lower() if re.fullmatch(r'0[xX][0-9a-fA-F]{40}',str(value)) else value


def reserved_address_keys(con):
    return {address_key(row[0]) for row in con.execute("SELECT address FROM payment_invoices")}


def has_unused_address(con, addresses):
    used = reserved_address_keys(con)
    return any(address_key(address) not in used for address in addresses)


def _migrate_invoice_table(con):
    columns = 'id, registration_id, address, amount, days, created_at, expires_at, status, txid, user_id'
    network_columns = 'invoice_id, network, chain_id, token_contract, token_decimals, required_confirmations, amount_units'
    con.execute(_INVOICE_TABLE.format(table='payment_invoices_upgraded'))
    con.execute(f'INSERT INTO payment_invoices_upgraded ({columns}) SELECT {columns} FROM payment_invoices')
    # Temporarily lift the child table so the parent can be rebuilt with FK enforcement on.
    con.execute(f'CREATE TEMP TABLE invoice_networks_saved AS SELECT {network_columns} FROM payment_invoice_networks')
    con.execute('DROP TABLE payment_invoice_networks')
    con.execute('DROP TABLE payment_invoices')
    con.execute('ALTER TABLE payment_invoices_upgraded RENAME TO payment_invoices')
    con.execute(_NETWORK_TABLE)
    con.execute(f'INSERT INTO payment_invoice_networks ({network_columns}) SELECT {network_columns} FROM temp.invoice_networks_saved')
    con.execute('DROP TABLE temp.invoice_networks_saved')


def init_tables(con):
    owns_transaction = not con.in_transaction
    if owns_transaction:
        con.execute('BEGIN IMMEDIATE')
    con.execute('SAVEPOINT invoice_registry_schema')
    try:
        con.execute(_INVOICE_TABLE.format(table='payment_invoices'))
        con.execute(_NETWORK_TABLE)
        columns = {row[1] for row in con.execute('PRAGMA table_info(payment_invoices)')}
        if 'payment_mode' not in columns:
            _migrate_invoice_table(con)
        con.execute('''CREATE UNIQUE INDEX IF NOT EXISTS invoice_dedicated_address
            ON payment_invoices(address) WHERE payment_mode='dedicated_address' ''')
        con.execute('''CREATE UNIQUE INDEX IF NOT EXISTS invoice_shared_amount
            ON payment_invoices(lower(address), shared_amount_units) WHERE payment_mode='shared_amount' ''')
        con.execute('''CREATE INDEX IF NOT EXISTS invoice_dedicated_wallet_expiry
            ON payment_invoices(lower(address), expires_at) WHERE payment_mode='dedicated_address' ''')
        columns = {row[1] for row in con.execute('PRAGMA table_info(pending_registrations)')}
        if 'session_hash' not in columns:
            con.execute("ALTER TABLE pending_registrations ADD COLUMN session_hash TEXT NOT NULL DEFAULT ''")
        if 'payment_network' not in columns:
            con.execute("ALTER TABLE pending_registrations ADD COLUMN payment_network TEXT NOT NULL DEFAULT 'TRC20'")
    except sqlite3.Error:
        con.execute('ROLLBACK TO invoice_registry_schema')
        con.execute('RELEASE invoice_registry_schema')
        if owns_transaction:
            con.rollback()
        raise
    con.execute('RELEASE invoice_registry_schema')
    if owns_transaction:
        con.commit()


def _shared_amount(con, address, base_amount, now):
    try:
        address = normalize_address(address, 'ERC20')
    except ValueError:
        return 'invoice_addresses_unavailable', None
    try:
        base_units = erc20_payment.amount_units(base_amount)
    except ValueError:
        return 'invoice_capacity_unavailable', None
    if base_units < erc20_payment.amount_units(network_details('ERC20')['minimum_payment_usdt']):
        return 'invoice_capacity_unavailable', None

    conflict = con.execute('''SELECT 1 FROM payment_invoices
        WHERE payment_mode = 'dedicated_address' AND lower(address) = ?
          AND status <> 'PAID' AND expires_at >= ? LIMIT 1''', (address, now)).fetchone()
    if conflict:
        return 'shared_wallet_waiting_for_previous_invoice', None

    start = base_units + SHARED_OFFSET_MIN
    stop = min(base_units + SHARED_OFFSET_MAX, MAX_AMOUNT_UNITS)
    reserved = {row[0] for row in con.execute('''SELECT shared_amount_units FROM payment_invoices
        WHERE payment_mode = 'shared_amount' AND lower(address) = ?
          AND shared_amount_units BETWEEN ? AND ?''', (address, start, stop))}
    for units in range(start, stop + 1):
        if units not in reserved:
            return '', units
    return 'invoice_capacity_unavailable', None


def shared_availability(con, address, base_amount, now=None):
    """Return a machine-readable blocker or an empty string when a slot is available."""
    return _shared_amount(con, address, base_amount, time.time() if now is None else now)[0]


def with_network(con, invoice):
    """Old rows without a side-table record always remain Tron invoices."""
    value=dict(invoice)
    mode=value.get('payment_mode', DEDICATED_ADDRESS)
    value['payment_mode']=mode
    row=con.execute('SELECT * FROM payment_invoice_networks WHERE invoice_id=?',(value['id'],)).fetchone()
    if row:
        saved=dict(row);details=network_details(saved['network'])
        if (saved['chain_id']!=details['chain_id'] or saved['token_contract']!=details['token_contract']
                or saved['token_decimals']!=details['token_decimals']
                or saved['required_confirmations']!=details['required_confirmations']
                or saved['amount_units']!=str(erc20_payment.amount_units(value['amount']))):
            raise ValueError('invalid_invoice_payment_context')
        value.update(details);value['amount_units']=saved['amount_units']
    else:
        if mode == SHARED_AMOUNT:
            raise ValueError('invalid_invoice_payment_context')
        value.update(network_details('TRC20'))
        value['amount_units']=str(erc20_payment.amount_units(value['amount']))
    if mode == SHARED_AMOUNT and (value['network'] != 'ERC20'
            or value['shared_amount_units'] != int(value['amount_units'])):
        raise ValueError('invalid_invoice_payment_context')
    return value


def allocate(con, registration, addresses, now=None, *, network=None,
             payment_mode=DEDICATED_ADDRESS, shared_address=''):
    now = time.time() if now is None else now
    old = con.execute('SELECT * FROM payment_invoices WHERE registration_id=?',(registration['id'],)).fetchone()
    if old:return with_network(con,old)
    registration=dict(registration)
    network=network or registration.get('payment_network','TRC20')
    details=network_details(network)
    units=erc20_payment.amount_units(registration['payment_amount'])
    if units<erc20_payment.amount_units(details['minimum_payment_usdt']):
        raise ValueError('invalid_membership_amount')
    shared_units = None
    if payment_mode == SHARED_AMOUNT:
        if network != 'ERC20':
            raise ValueError('invalid_payment_network')
        reason, shared_units = _shared_amount(con, shared_address, registration['payment_amount'], now)
        if reason:
            raise ValueError(reason)
        address = normalize_address(shared_address, network)
        units = shared_units
    elif payment_mode == DEDICATED_ADDRESS:
        used = reserved_address_keys(con)
        address = None
        for candidate in addresses:
            try:
                normalized = normalize_address(candidate, network)
            except ValueError:
                continue
            if address_key(normalized) not in used:
                address = normalized
                break
        if not address:
            raise ValueError('invoice_addresses_unavailable')
    else:
        raise ValueError('invalid_payment_mode')
    identifier = secrets.token_urlsafe(24)
    con.execute('''INSERT INTO payment_invoices(id,registration_id,address,amount,days,created_at,expires_at,
        payment_mode,shared_amount_units) VALUES(?,?,?,?,?,?,?,?,?)''',
                (identifier,registration['id'],address,units / USDT_SCALE,registration['membership_days'],
                 now,now+86400,payment_mode,shared_units))
    con.execute('''INSERT INTO payment_invoice_networks(invoice_id,network,chain_id,token_contract,
        token_decimals,required_confirmations,amount_units) VALUES(?,?,?,?,?,?,?)''',
        (identifier,network,details['chain_id'],details['token_contract'],6,
         details['required_confirmations'],str(units)))
    return with_network(con,con.execute('SELECT * FROM payment_invoices WHERE id=?',(identifier,)).fetchone())
