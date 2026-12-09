"""Read-only Ethereum-mainnet USDT receipt verification.

This accepts a canonical successful Transfer after twelve execution blocks. That
depth is an application acceptance policy, not a claim of Ethereum finality.
The fixed public RPC remains a trusted chain-data dependency; no signer, wallet
key, configurable RPC URL or transaction-submission method is used.

Protocol sources: https://ethereum.org/developers/docs/apis/json-rpc/,
https://eips.ethereum.org/EIPS/eip-20,
https://tether.to/en/supported-protocols/ and https://ethereum.publicnode.com/.
"""
from datetime import datetime
from decimal import Decimal, InvalidOperation, localcontext
import json
import re
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request

from provider_http import provider_urlopen

NETWORK = 'ERC20'
CHAIN_ID = 1
USDT_CONTRACT = '0xdac17f958d2ee523a2206206994597c13d831ec7'
DECIMALS = 6
MIN_CONFIRMATIONS = 12
RPC_ENDPOINT = 'https://ethereum-rpc.publicnode.com'
TRANSFER_TOPIC = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
MAX_RESPONSE_BYTES = 2_000_000
MAX_LOGS = 4096
MAX_BLOCK_TRANSACTIONS = 8192
MAX_VERIFY_SECONDS = 45
READ_METHODS = frozenset({'eth_chainId', 'eth_getTransactionReceipt',
    'eth_getBlockByNumber', 'eth_call', 'eth_blockNumber'})


class PaymentVerificationError(ValueError):
    def __init__(self, code='payment_not_confirmed'):
        self.code = code
        super().__init__(code)


class PaymentPending(PaymentVerificationError):
    def __init__(self, code='payment_pending', *, confirmations=0):
        self.confirmations = confirmations
        self.required_confirmations = MIN_CONFIRMATIONS
        super().__init__(code)


def normalized_evm_address(value):
    """Validate nonzero address bytes; normalize case, without an EIP-55 claim."""
    if not isinstance(value, str) or not re.fullmatch(r'0[xX][0-9a-fA-F]{40}', value.strip()):
        raise PaymentVerificationError('invalid_ethereum_wallet')
    result = value.strip().lower()
    if int(result[2:], 16) == 0:
        raise PaymentVerificationError('invalid_ethereum_wallet')
    return result


def normalize_txid(value):
    if not isinstance(value, str):
        raise PaymentVerificationError('invalid_transaction_id')
    value = value.strip()
    if value[:2].lower() == '0x':
        value = value[2:]
    if not re.fullmatch(r'[0-9a-fA-F]{64}', value) or int(value, 16) == 0:
        raise PaymentVerificationError('invalid_transaction_id')
    return '0x' + value.lower()


def amount_units(value):
    """Return exact micro-USDT, rejecting excess precision instead of rounding."""
    try:
        if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
            raise ValueError()
        amount = Decimal(str(value))
        if not amount.is_finite() or not 0 < amount <= 100000:
            raise ValueError()
        with localcontext() as context:
            context.prec = 100
            scaled = amount * 10 ** DECIMALS
            if scaled != scaled.to_integral_value():
                raise ValueError()
            return int(scaled)
    except (InvalidOperation, ValueError, OverflowError):
        raise PaymentVerificationError('invalid_membership_amount') from None


def _quantity(value):
    if (not isinstance(value, str) or len(value) > 66
            or not re.fullmatch(r'0x(?:0|[1-9a-fA-F][0-9a-fA-F]*)', value)):
        raise PaymentVerificationError('payment_receipt_invalid')
    return int(value, 16)


def _data32(value):
    if not isinstance(value, str) or not re.fullmatch(r'0x[0-9a-fA-F]{64}', value):
        raise PaymentVerificationError('payment_receipt_invalid')
    return value.lower()


def _address_topic(value):
    data = _data32(value)
    if data[2:26] != '0' * 24:
        raise PaymentVerificationError('payment_receipt_invalid')
    return normalized_evm_address('0x' + data[-40:])


def _unix_seconds(value):
    try:
        if isinstance(value, datetime):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError()
            value = value.timestamp()
        if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
            raise ValueError()
        result = Decimal(str(value))
        if not result.is_finite() or not 0 <= result < 2 ** 64:
            raise ValueError()
        return result
    except (ValueError, InvalidOperation, OverflowError):
        raise PaymentVerificationError('invalid_invoice_window') from None


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError()
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError()


class _RPC:
    def __init__(self, requester):
        self.requester = requester
        self.deadline = time.monotonic() + MAX_VERIFY_SECONDS
        self.identifier = 0

    def __call__(self, method, parameters):
        if method not in READ_METHODS:
            raise PaymentVerificationError('payment_rpc_method_not_allowed')
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise URLError('ethereum_rpc_timeout')
        self.identifier += 1
        request = Request(RPC_ENDPOINT, method='POST',
            headers={'Content-Type': 'application/json', 'Accept': 'application/json',
                     'User-Agent': 'ArashAI-read-only-payment-verifier/54'},
            data=json.dumps({'jsonrpc': '2.0', 'id': self.identifier,
                             'method': method, 'params': parameters}, allow_nan=False).encode())
        # No Authorization or wallet credential can enter this fixed request.
        try:
            with self.requester(request, timeout=min(8.0, remaining)) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as error:
            try:
                error.read(16000)
            finally:
                error.close()
            raise HTTPError(RPC_ENDPOINT, error.code, 'ethereum_rpc_http_error', {}, None) from None
        if (not isinstance(raw, bytes) or len(raw) > MAX_RESPONSE_BYTES
                or time.monotonic() > self.deadline):
            raise URLError('ethereum_rpc_response_unavailable')
        try:
            result = json.loads(raw, object_pairs_hook=_unique_object,
                                parse_constant=_reject_constant)
        except (ValueError, TypeError, RecursionError):
            raise URLError('ethereum_rpc_response_invalid') from None
        if (not isinstance(result, dict) or result.get('jsonrpc') != '2.0'
                or type(result.get('id')) is not int or result['id'] != self.identifier
                or 'error' in result or 'result' not in result):
            raise URLError('ethereum_rpc_response_invalid')
        return result['result']


def _canonical_block(value, number, block_hash, transaction_index, txid):
    if not isinstance(value, dict):
        raise PaymentVerificationError('payment_block_not_canonical')
    if _quantity(value.get('number')) != number or _data32(value.get('hash')) != block_hash:
        raise PaymentVerificationError('payment_block_not_canonical')
    timestamp = _quantity(value.get('timestamp'))
    transactions = value.get('transactions')
    if (not isinstance(transactions, list) or len(transactions) > MAX_BLOCK_TRANSACTIONS
            or transaction_index >= len(transactions)
            or any(not isinstance(item, str) or not re.fullmatch(r'0x[0-9a-fA-F]{64}', item)
                   for item in transactions)
            or transactions[transaction_index].lower() != txid
            or sum(item.lower() == txid for item in transactions) != 1):
        raise PaymentVerificationError('payment_block_not_canonical')
    return timestamp


def verify_erc20_payment(txid, wallet, expected_amount, created_at, expires_at, *,
                         requester=provider_urlopen, exact_amount=False):
    """Validate one sufficient official USDT Transfer, without sending a transaction.

    Replay ownership and atomic account activation belong to the invoice DB.
    Shared receiving addresses require one Transfer with the exact invoice amount.
    Multiple individually insufficient transfers are not silently aggregated.
    """
    txid = normalize_txid(txid)
    wallet = normalized_evm_address(wallet)
    expected_units = amount_units(expected_amount)
    created, expires = _unix_seconds(created_at), _unix_seconds(expires_at)
    if expires <= created:
        raise PaymentVerificationError('invalid_invoice_window')
    rpc = _RPC(requester)
    if _quantity(rpc('eth_chainId', [])) != CHAIN_ID:
        raise PaymentVerificationError('payment_wrong_network')
    receipt = rpc('eth_getTransactionReceipt', [txid])
    if receipt is None:
        raise PaymentPending()
    if not isinstance(receipt, dict) or _data32(receipt.get('transactionHash')) != txid:
        raise PaymentVerificationError('payment_receipt_invalid')
    if _quantity(receipt.get('status')) != 1:
        raise PaymentVerificationError('payment_transaction_failed')
    number = _quantity(receipt.get('blockNumber'))
    block_hash = _data32(receipt.get('blockHash'))
    transaction_index = _quantity(receipt.get('transactionIndex'))
    block_tag = hex(number)
    timestamp = _canonical_block(rpc('eth_getBlockByNumber', [block_tag, False]),
                                 number, block_hash, transaction_index, txid)
    if not created <= timestamp <= expires:
        raise PaymentVerificationError('payment_outside_invoice_window')
    decimals = rpc('eth_call', [{'to': USDT_CONTRACT, 'data': '0x313ce567'}, block_tag])
    if int(_data32(decimals), 16) != DECIMALS:
        raise PaymentVerificationError('payment_token_decimals_mismatch')
    logs = receipt.get('logs')
    if not isinstance(logs, list) or len(logs) > MAX_LOGS:
        raise PaymentVerificationError('payment_receipt_invalid')
    matches = []
    recipient_found = False
    previous_index = -1
    for log in logs:
        if not isinstance(log, dict):
            raise PaymentVerificationError('payment_receipt_invalid')
        if ('removed' in log and log['removed'] is not False
                or _data32(log.get('transactionHash')) != txid
                or _data32(log.get('blockHash')) != block_hash
                or _quantity(log.get('blockNumber')) != number
                or _quantity(log.get('transactionIndex')) != transaction_index):
            raise PaymentVerificationError('payment_receipt_invalid')
        index = _quantity(log.get('logIndex'))
        if index <= previous_index:
            raise PaymentVerificationError('payment_receipt_invalid')
        previous_index = index
        contract = normalized_evm_address(log.get('address'))
        topics = log.get('topics')
        if not isinstance(topics, list) or len(topics) > 4:
            raise PaymentVerificationError('payment_receipt_invalid')
        topics = [_data32(item) for item in topics]
        if contract != USDT_CONTRACT or not topics or topics[0] != TRANSFER_TOPIC:
            continue
        if len(topics) != 3:
            raise PaymentVerificationError('payment_receipt_invalid')
        sender, recipient = _address_topic(topics[1]), _address_topic(topics[2])
        units = int(_data32(log.get('data')), 16)
        if recipient != wallet:
            continue
        recipient_found = True
        matches_amount = units == expected_units if exact_amount else units >= expected_units
        if matches_amount:
            matches.append((sender, units, index))
    if not matches:
        code = 'payment_exact_amount_required' if exact_amount and recipient_found else 'payment_not_found_or_mismatch'
        raise PaymentVerificationError(code)
    head = _quantity(rpc('eth_blockNumber', []))
    confirmations = max(0, head - number + 1)
    if confirmations < MIN_CONFIRMATIONS:
        raise PaymentPending('payment_pending_confirmations', confirmations=confirmations)
    # Re-read the same canonical height after checking depth; a changed branch
    # cannot be accepted using a receipt from the earlier branch.
    checked_timestamp = _canonical_block(rpc('eth_getBlockByNumber', [block_tag, False]),
                                         number, block_hash, transaction_index, txid)
    if checked_timestamp != timestamp:
        raise PaymentVerificationError('payment_block_not_canonical')
    sender, units, index = matches[0]
    return {'network': NETWORK, 'chain_id': CHAIN_ID, 'token_contract': USDT_CONTRACT,
            'txid': txid, 'amount': units / 10 ** DECIMALS, 'amount_units': str(units),
            'from': sender, 'to': wallet, 'block_timestamp': timestamp * 1000,
            'block_number': number, 'block_hash': block_hash, 'log_index': index,
            'confirmations': confirmations, 'required_confirmations': MIN_CONFIRMATIONS}
