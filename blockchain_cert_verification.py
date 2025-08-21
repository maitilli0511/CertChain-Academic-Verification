# blockchain_certificates.py
from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import List, Optional, Dict, Any
import json, hashlib, hmac, datetime

# -------- Helpers --------
def sha256_hex(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def hmac_sha256_hex(secret: str, message: str) -> str:
    return hmac.new(secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()

def now_iso() -> str:
    return datetime.datetime.utcnow().replace(microsecond=0).isoformat() + "Z"

# -------- Data models --------
@dataclass
class Certificate:
    cert_id: str
    student_name: str
    course: str
    grade: str
    issue_date: str
    issuer: str
    issuer_signature: str = ""   # filled by issuer

    def core_string(self) -> str:
        # canonical string to sign/verify (order matters)
        return "|".join([
            self.cert_id, self.student_name, self.course,
            self.grade, self.issue_date, self.issuer
        ])

@dataclass
class Block:
    index: int
    timestamp: str
    certificate: Certificate
    previous_hash: str
    nonce: int = 0
    hash: str = ""

    def compute_hash(self) -> str:
        block_dict = {
            "index": self.index,
            "timestamp": self.timestamp,
            "certificate": asdict(self.certificate),
            "previous_hash": self.previous_hash,
            "nonce": self.nonce,
        }
        return sha256_hex(json.dumps(block_dict, sort_keys=True))

class Blockchain:
    def __init__(self, difficulty: int = 3):
        self.chain: List[Block] = []
        self.difficulty = difficulty
        self.issuer_registry: Dict[str, str] = {}  # issuer -> shared secret (HMAC)
        self._create_genesis()

    # ---- Issuer management ----
    def register_issuer(self, issuer: str, shared_secret: str) -> None:
        self.issuer_registry[issuer] = shared_secret

    def sign_certificate(self, cert: Certificate) -> Certificate:
        secret = self.issuer_registry.get(cert.issuer)
        if not secret:
            raise ValueError(f"Issuer '{cert.issuer}' is not registered.")
        cert.issuer_signature = hmac_sha256_hex(secret, cert.core_string())
        return cert

    def verify_signature(self, cert: Certificate) -> bool:
        secret = self.issuer_registry.get(cert.issuer)
        if not secret:
            return False
        expected = hmac_sha256_hex(secret, cert.core_string())
        return hmac.compare_digest(expected, cert.issuer_signature)

    # ---- Core blockchain ----
    def _create_genesis(self) -> None:
        genesis_cert = Certificate(
            cert_id="GENESIS",
            student_name="",
            course="",
            grade="",
            issue_date=now_iso(),
            issuer="SYSTEM",
            issuer_signature=""
        )
        genesis = Block(
            index=0,
            timestamp=now_iso(),
            certificate=genesis_cert,
            previous_hash="0"*64
        )
        genesis.hash = genesis.compute_hash()
        self.chain.append(genesis)

    def last_block(self) -> Block:
        return self.chain[-1]

    def _mine(self, block: Block) -> str:
        prefix = "0" * self.difficulty
        while True:
            h = block.compute_hash()
            if h.startswith(prefix):
                return h
            block.nonce += 1

    def add_certificate(self, cert: Certificate) -> Block:
        # sign if not signed; else verify
        if not cert.issuer_signature:
            cert = self.sign_certificate(cert)
        elif not self.verify_signature(cert):
            raise ValueError("Invalid issuer signature.")

        block = Block(
            index=self.last_block().index + 1,
            timestamp=now_iso(),
            certificate=cert,
            previous_hash=self.last_block().hash,
            nonce=0
        )
        block.hash = self._mine(block)
        self.chain.append(block)
        return block

    # ---- Validation & queries ----
    def is_chain_valid(self) -> bool:
        prefix = "0" * self.difficulty
        for i in range(1, len(self.chain)):
            curr = self.chain[i]
            prev = self.chain[i - 1]
            # hash integrity
            if curr.hash != curr.compute_hash():
                return False
            # PoW
            if not curr.hash.startswith(prefix):
                return False
            # link
            if curr.previous_hash != prev.hash:
                return False
            # signature
            if not self.verify_signature(curr.certificate):
                return False
        return True

    def find_certificate(self, cert_id: str) -> Optional[Certificate]:
        for b in self.chain:
            if b.certificate.cert_id == cert_id:
                return b.certificate
        return None

    def verify_certificate(self, cert_id: str) -> Dict[str, Any]:
        cert = self.find_certificate(cert_id)
        result = {
            "cert_id": cert_id,
            "exists_on_chain": cert is not None,
            "issuer_signature_valid": False,
            "chain_valid": self.is_chain_valid(),
            "details": None
        }
        if cert:
            result["issuer_signature_valid"] = self.verify_signature(cert)
            result["details"] = asdict(cert)
        return result

    def summary(self) -> List[Dict[str, Any]]:
        return [
            {
                "index": b.index,
                "timestamp": b.timestamp,
                "previous_hash": b.previous_hash[:10] + "...",
                "hash": b.hash[:10] + "...",
                "cert_id": b.certificate.cert_id,
                "issuer": b.certificate.issuer,
                "student": b.certificate.student_name,
                "course": b.certificate.course,
                "grade": b.certificate.grade,
            }
            for b in self.chain
        ]

    # ---- Optional: export/import ----
    def export_json(self, path: str) -> None:
        data = [{
            "index": b.index,
            "timestamp": b.timestamp,
            "previous_hash": b.previous_hash,
            "hash": b.hash,
            "nonce": b.nonce,
            "certificate": asdict(b.certificate),
        } for b in self.chain]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

# ===== Demo / Example run =====
if __name__ == "__main__":
    bc = Blockchain(difficulty=3)

    # Register issuers (shared secret only for demo—use public-key crypto in production)
    bc.register_issuer("ABC University", "abc-issuer-secret-123")
    bc.register_issuer("XYZ Institute of Tech", "xyz-issuer-secret-789")

    # Add certificates
    certs = [
        Certificate("CERT-2025-0001", "Maithily S", "Blockchain Fundamentals", "A",  "2025-06-10", "ABC University"),
        Certificate("CERT-2025-0002", "Rohit Kumar", "Data Mining",            "A+", "2025-06-12", "ABC University"),
        Certificate("CERT-2025-0101", "Ananya Iyer", "Distributed Systems",    "B+", "2025-06-20", "XYZ Institute of Tech"),
    ]
    for c in certs:
        bc.add_certificate(c)

    print("=== BLOCKCHAIN SUMMARY ===")
    print(json.dumps(bc.summary(), indent=2))

    print("\n=== VERIFY SPECIFIC CERTIFICATES ===")
    for cid in ["CERT-2025-0001", "CERT-2025-0101", "CERT-DOES-NOT-EXIST"]:
        print(json.dumps(bc.verify_certificate(cid), indent=2))

    print("\n=== IS CHAIN VALID? ===")
    print(bc.is_chain_valid())

    # Tampering demo
    print("\n=== TAMPERING DEMO: change grade of CERT-2025-0002 to 'C' ===")
    target = bc.find_certificate("CERT-2025-0002")
    if target:
        target.grade = "C"  # malicious change after issuance
        print("Tampered locally.")

    print("\n=== RE-VERIFY AFTER TAMPER ===")
    print("Chain valid now?:", bc.is_chain_valid())
    print(json.dumps(bc.verify_certificate("CERT-2025-0002"), indent=2))

    # Optional: export for your report
    # bc.export_json("certificate_blockchain.json")
