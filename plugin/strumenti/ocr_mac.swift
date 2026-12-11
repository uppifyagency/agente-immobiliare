// OCR con il motore integrato di macOS (Vision, italiano), sul Mac dell'agenzia: niente servizi esterni.
// È la controparte di ocr_windows.ps1, con gli stessi argomenti e la stessa uscita.
//
//   swift ocr_mac.swift <cartella con i .png> <uscita.json> [filtro]
//
// Scrive {"<nome del file>": "<testo>"} per i PNG della cartella (filtro predefinito: *-Domanda-p*.png, jolly * e ?). Riprende da un'uscita già scritta: rilegge solo i file che mancano.
import Foundation
import Vision

let argomenti = CommandLine.arguments
guard argomenti.count >= 3 else {
    FileHandle.standardError.write("uso: swift ocr_mac.swift <cartella> <uscita.json> [filtro]\n".data(using: .utf8)!)
    exit(2)
}
let cartella = URL(fileURLWithPath: argomenti[1], isDirectory: true)
let uscita = URL(fileURLWithPath: argomenti[2])
let filtro = argomenti.count > 3 ? argomenti[3] : "*-Domanda-p*.png"

func corrisponde(_ nome: String, _ modello: String) -> Bool {
    NSPredicate(format: "SELF LIKE %@", modello).evaluate(with: nome)  // * e ? come nel -Filter di PowerShell
}

func salva(_ testi: [String: String]) throws {
    let dati = try JSONSerialization.data(withJSONObject: testi, options: [.prettyPrinted, .sortedKeys])
    try dati.write(to: uscita, options: .atomic)
}

var testi: [String: String] = [:]
if let dati = try? Data(contentsOf: uscita),
   let letti = try? JSONSerialization.jsonObject(with: dati) as? [String: String] {
    testi = letti
}

let nomi = try FileManager.default.contentsOfDirectory(atPath: cartella.path)
    .filter { corrisponde($0, filtro) && testi[$0] == nil }
    .sorted()

var n = 0
for nome in nomi {
    let richiesta = VNRecognizeTextRequest()
    richiesta.recognitionLevel = .accurate
    richiesta.recognitionLanguages = ["it-IT"]
    richiesta.usesLanguageCorrection = true
    let gestore = VNImageRequestHandler(url: cartella.appendingPathComponent(nome), options: [:])
    try gestore.perform([richiesta])
    let righe = (richiesta.results ?? []).compactMap { $0.topCandidates(1).first?.string }
    testi[nome] = righe.joined(separator: "\n")
    n += 1
    if n % 100 == 0 {
        try salva(testi)
        print("\(n)/\(nomi.count)")
    }
}
try salva(testi)
print("pagine lette ora: \(n), in tutto: \(testi.count)")
