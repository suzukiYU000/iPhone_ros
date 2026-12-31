#if os(iOS)
import Combine
import Foundation
import Network
import CryptoKit
import Darwin
import Security

// One per installation/signing group. Never put the shared secret in settings,
// logs, the app bundle, or a synchronizable keychain item.
private enum PairingKey {
    private static var item: [String:Any] {
        [kSecClass as String:kSecClassGenericPassword,
         kSecAttrService as String:(Bundle.main.bundleIdentifier ?? "jp.lab.PhoneROS") + ".tcp",
         kSecAttrAccount as String:"phone-key-v1"]
    }
    private static func generate() throws -> String {
        var bytes = [UInt8](repeating:0,count:10)
        let result = SecRandomCopyBytes(kSecRandomDefault,bytes.count,&bytes)
        guard result == errSecSuccess else { throw Failure() }
        return bytes.map {String(format:"%02X",$0)}.joined()
    }
    struct Failure: Error {}
    static func current() throws -> String {
        var query = item
        query[kSecReturnData as String] = true
        query[kSecMatchLimit as String] = kSecMatchLimitOne
        var result: CFTypeRef?
        let status = SecItemCopyMatching(query as CFDictionary,&result)
        if status == errSecItemNotFound { return try replace() }
        guard status == errSecSuccess, let data = result as? Data,
              let value = String(data:data,encoding:.ascii), value.count == 20,
              value.allSatisfy({$0.isHexDigit}) else { throw Failure() }
        return value
    }
    @discardableResult static func replace() throws -> String {
        let value = try generate()
        let attrs: [String:Any] = [kSecValueData as String:Data(value.utf8),
            kSecAttrAccessible as String:kSecAttrAccessibleWhenUnlockedThisDeviceOnly]
        var status = SecItemUpdate(item as CFDictionary,attrs as CFDictionary)
        if status == errSecItemNotFound {
            let entry = item.merging(attrs) { _,new in new }
            status = SecItemAdd(entry as CFDictionary,nil)
        }
        guard status == errSecSuccess else { throw Failure() }
        return value
    }
}

func wifiAddress() -> String {
    var first: UnsafeMutablePointer<ifaddrs>?
    guard getifaddrs(&first) == 0, let head = first else { return "未接続" }
    defer { freeifaddrs(head) }
    var p = first
    while let item = p?.pointee {
        if String(cString:item.ifa_name) == "en0", let a = item.ifa_addr, Int32(a.pointee.sa_family) == AF_INET {
            var s = [CChar](repeating:0,count:128)
            if getnameinfo(a,socklen_t(a.pointee.sa_len),&s,128,nil,0,NI_NUMERICHOST) == 0 { return String(cString:s) }
        }
        p = item.ifa_next
    }
    return "未接続"
}

// All mutable connection state is confined to the main queue.
final class Link: ObservableObject {
    @Published var status = "停止中"
    @Published var active = false
    @Published var online = false
    @Published var feedback = ""
    @Published private(set) var key = ""
    @Published var ip = ""
    @Published private(set) var sentRate = 0
    @Published private(set) var dropRate = 0
    private var listener:NWListener?
    private var peer:NWConnection?
    private var buffer = Data()
    private var digest = ""
    private var pending = 0, sent = 0, dropped = 0
    private var lastReply = Date()
    private var timer:Timer?
    var groupedKey: String {
        stride(from:0,to:key.count,by:4).map { String(key.dropFirst($0).prefix(4)) }.joined(separator:" ")
    }
    func renewKey() {
        guard !active else { return }
        do {
            try PairingKey.replace()
            status = "再発行済み・待受開始で確認できます"
        } catch { status = "再発行できません。キーチェーンを確認してください" }
    }
    func start() {
        guard !active else {return}
        do {
            let savedKey = try PairingKey.current()
            let l = try NWListener(using:.tcp,on:49200)
            listener = l
            active = true
            key = savedKey
            ip = wifiAddress()
            status = "起動中"
            l.stateUpdateHandler = { [weak self, weak l] state in
                guard let self, let l, self.listener === l else { return }
                switch state {
                case .ready: self.status = "接続待ち"
                case .failed(let e): self.stop(); self.status = e.localizedDescription
                default: break
                }
            }
            l.newConnectionHandler = { [weak self, weak l] c in
                guard let self, let l, self.listener === l, self.peer == nil else { c.cancel(); return }
                self.accept(c)
            }
            l.start(queue:.main)
            let refresh = Timer(timeInterval:1,repeats:true) { [weak self] _ in
                guard let self else {return}
                self.ip = wifiAddress()
                self.sentRate = self.sent; self.dropRate = self.dropped
                self.sent = 0; self.dropped = 0
                if self.peer != nil && Date().timeIntervalSince(self.lastReply) > 10 {self.disconnect()}
            }
            timer = refresh
            RunLoop.main.add(refresh,forMode:.common)
        } catch is PairingKey.Failure {
            status = "接続キーを読み書きできません。ロックとアプリの署名を確認してください"
        } catch {status = error.localizedDescription}
    }
    private func accept(_ c:NWConnection) {
        peer = c
        status = "認証中"
        lastReply = Date()
        let nonce = UUID().uuidString
        digest = Data(HMAC<SHA256>.authenticationCode(for:Data(nonce.utf8),using:SymmetricKey(data:Data(key.utf8)))).base64EncodedString()
        c.stateUpdateHandler = { [weak self, weak c] state in
            guard let self, let c, self.peer === c else {return}
            switch state {
            case .ready:
                c.send(content:Data((nonce+"\n").utf8),completion:.idempotent)
                self.read(c)
            case .failed, .cancelled: self.disconnect()
            default: break
            }
        }
        c.start(queue:.main)
    }
    private func read(_ c:NWConnection) {
        c.receive(minimumIncompleteLength:1,maximumLength:4096) { [weak self, weak c] bytes,_,end,error in
            guard let self, let c, self.peer === c else {return}
            if let bytes { self.buffer.append(bytes) }
            while let i = self.buffer.firstIndex(of:10) {
                let line = String(decoding:self.buffer[..<i],as:UTF8.self)
                self.buffer.removeSubrange(...i)
                self.lastReply = Date()
                if !self.online {
                    guard line == self.digest else { self.disconnect(); self.status = "キー不一致・再入力待ち"; return }
                    self.digest = ""
                    self.status = "接続中"; self.online = true
                    self.emit("hello",[1])
                } else if line.hasPrefix("msg ") { self.feedback = String(line.dropFirst(4).prefix(200)) }
            }
            if end || error != nil || self.buffer.count > 4096 {self.disconnect()} else {self.read(c)}
        }
    }
    func emit(_ kind:String,_ values:[Any],_ time:Double = Date().timeIntervalSince1970) {
        guard let c = peer, online else {return}
        guard pending < 64, (pending < 12 || !["jpeg","depth","confidence","audio"].contains(kind)),
              var data = try? JSONSerialization.data(withJSONObject:[kind,time,values] as [Any]) else {dropped += 1; return}
        data.append(10); pending += 1
        c.send(content:data,completion:.contentProcessed { [weak self, weak c] error in
            guard let self, let c, self.peer === c else {return}
            self.pending -= 1
            if error != nil {self.disconnect()} else {self.sent += 1}
        })
    }
    private func disconnect() {
        peer?.cancel(); peer = nil; buffer = Data(); pending = 0; digest = ""
        sentRate = 0; dropRate = 0; sent = 0; dropped = 0
        online = false; status = "再接続待ち"; feedback = ""
    }
    func stop() {
        timer?.invalidate(); listener?.cancel(); listener = nil
        disconnect(); active = false; key = ""; status = "停止中"
    }
}
#endif
