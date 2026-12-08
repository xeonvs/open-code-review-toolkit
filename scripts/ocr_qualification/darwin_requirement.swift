// Run on a trusted Mac against an official Darwin asset after verifying its release checksum.
// Prints the full-file SHA-256 and Apple's serialized launch requirement for that executable.
import CryptoKit
import Foundation
import LightweightCodeRequirements
import Security

guard CommandLine.arguments.count == 2 else { exit(2) }
let url = URL(fileURLWithPath: CommandLine.arguments[1])
do {
    let digest = SHA256.hash(data: try Data(contentsOf: url))
    var code: SecStaticCode?
    var info: CFDictionary?
    guard SecStaticCodeCreateWithPath(url as CFURL, [], &code) == errSecSuccess,
          let code,
          SecStaticCodeCheckValidity(code, [], nil) == errSecSuccess,
          SecCodeCopySigningInformation(code, SecCSFlags(rawValue: kSecCSSigningInformation), &info) == errSecSuccess,
          let cdhash = (info as NSDictionary?)?[kSecCodeInfoUnique] as? Data,
          cdhash.count == 20 else { exit(1) }
    let process = Process()
    process.launchRequirement = try LaunchCodeRequirement.allOf { CodeDirectoryHash(cdhash) }
    guard let requirement = process.value(forKey: "launchRequirementData") as? Data,
          SHA256.hash(data: try Data(contentsOf: url)) == digest else { exit(1) }
    print(digest.map { String(format: "%02x", $0) }.joined(), requirement.base64EncodedString())
} catch {
    FileHandle.standardError.write(Data("Could not read the asset or build its launch requirement.\n".utf8))
    exit(1)
}
