import AVFoundation
import AppKit
import Foundation
import SwiftUI

struct SlimeCLIConfig {
    let daemonURL: String
    let smokeTest: Bool

    static func parse(arguments: [String], environment: [String: String]) -> SlimeCLIConfig {
        var daemonURL = environment["SSME_DAEMON_URL"]?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        var smokeTest = false

        var idx = 1
        while idx < arguments.count {
            let arg = arguments[idx]
            if arg == "--smoke-test" {
                smokeTest = true
            } else if arg == "--daemon-url", idx + 1 < arguments.count {
                daemonURL = arguments[idx + 1]
                idx += 1
            } else if arg.hasPrefix("--daemon-url=") {
                daemonURL = String(arg.dropFirst("--daemon-url=".count))
            }
            idx += 1
        }

        if daemonURL.isEmpty {
            daemonURL = "http://127.0.0.1:8765"
        }

        return SlimeCLIConfig(daemonURL: daemonURL, smokeTest: smokeTest)
    }
}

@MainActor
func runSmokeTest(daemonURL: String) -> Int32 {
    func assertCheck(_ condition: Bool, _ message: String) -> Bool {
        if !condition {
            fputs("SSMESlime smoke-test FAILED: \(message)\n", stderr)
            return false
        }
        return true
    }

    let samplePngB64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

    let closed = [("com.apple.SecurityAgent", "SecurityAgent"), ("com.apple.UserNotificationCenter", "UserNotificationCenter"), (nil, "coreautha"), ("com.apple.CoreLocationAgent", "CoreLocationAgent"), ("com.apple.systempreferences", "System Settings")] as [(String?, String?)]
    guard assertCheck(closed.allSatisfy { Borrow.guardsTheMac($0.0, $0.1) }, "A window that guards the Mac could be clicked"),
          assertCheck(!Borrow.guardsTheMac("com.apple.iWork.Numbers", "Numbers"), "Ordinary windows cannot be clicked") else { return 1 }

    let alone = [CGRect(x: 0, y: 0, width: 1512, height: 982)], wide = CGSize(width: 1440, height: 900)
    let left = CGRect(x: -1440, y: 0, width: 1440, height: 900), edge = CGPoint(x: -3, y: 400)
    guard assertCheck(MirrorScreen.wayBack(edge, mirror: left, theirs: alone, last: CGPoint(x: 4, y: 400)) == CGPoint(x: 4, y: 400), "The pointer was not sent back where it was"),
          assertCheck(MirrorScreen.wayBack(edge, mirror: left, theirs: alone, last: nil) == CGPoint(x: 2, y: 400), "The pointer was not sent back to the nearest edge"),
          assertCheck(MirrorScreen.wayBack(CGPoint(x: 700, y: 400), mirror: left, theirs: alone, last: nil) == nil, "The pointer was moved on the person's own screen") else { return 1 }
    guard assertCheck(MirrorScreen.corner(of: alone, for: wide, lively: ["br"]) == CGPoint(x: -1440, y: 982), "The invisible screen touches a corner that opens something"),
          assertCheck(MirrorScreen.corner(of: alone, for: wide, lively: []) == CGPoint(x: 1512, y: 982), "The invisible screen left its usual place"),
          assertCheck(MirrorScreen.corner(of: alone, for: wide, lively: ["br", "bl"]) == CGPoint(x: 1512, y: -900), "The invisible screen did not find a quiet corner") else { return 1 }
    guard assertCheck(AppHand.shortcut(letter: "S", modifiers: 0) == "cmd+s" && AppHand.shortcut(letter: "S", modifiers: 1) == "cmd+shift+s" && AppHand.shortcut(letter: "V", modifiers: 7) == "cmd+shift+alt+ctrl+v", "A menu shortcut is misread"),
          assertCheck(AppHand.shortcut(letter: nil, modifiers: 0) == nil && AppHand.shortcut(letter: "F", modifiers: 8) == nil && AppHand.shortcut(letter: "é", modifiers: 0) == nil, "A menu without a usable shortcut was given one") else { return 1 }
    let dressed: [(String, Costume.Wish?)] = [
        ("Change d'habit", .change), ("change de chapeau", .change), ("Change your outfit", .change), ("habille-toi autrement", .change), ("Mets un bonnet de Noël", .wear(.santa)), ("mets tes lunettes de soleil", .wear(.sunglasses)),
        ("Habille-toi en détective", .wear(.detective)), ("wear a top hat", .wear(.secretary)), ("mets une écharpe", .wear(.scarf)), ("Enlève ton chapeau", .bare), ("take off your hat", .bare),
        ("mets le nom du chef en haut", nil), ("Change le titre du document", nil), ("mets un casque audio dans mon panier", nil), ("ouvre mes notes", nil), ("écris une lettre pour Noël", nil), ("cherche un chapeau rouge", nil)
    ]
    for (said, wanted) in dressed {
        guard assertCheck(Costume.wish(in: said) == wanted, "« \(said) » was understood as \(String(describing: Costume.wish(in: said)))") else { return 1 }
    }
    let route = SlimeRoute(from: CGPoint(x: 900, y: 20), to: CGPoint(x: 400, y: 30)), pace = stride(from: 0.0, through: route.seconds, by: 1.0 / 60).map { route.step(at: $0).place }
    guard assertCheck(route.way == -1 && route.step(at: 0).place == route.from && route.step(at: route.seconds).place == route.to, "The avatar does not start or arrive where it should"),
          assertCheck(zip(pace, pace.dropFirst()).allSatisfy { $1.x <= $0.x + 0.01 && $0.x - $1.x < 12 }, "The avatar jumps from one place to another instead of walking"),
          assertCheck((pace.map(\.y).max() ?? 0) > 38, "The avatar slides instead of hopping") else { return 1 }
    var dice = SystemRandomNumberGenerator()
    let ground = CGRect(x: 0, y: 70, width: 1512, height: 880), body = CGRect(x: 1330, y: 76, width: 158, height: 158), pointer = CGPoint(x: 700, y: 140)
    for chosen in [false, true] {
        let world = SlimeWorld(free: ground, here: body, home: chosen ? body : CGRect(x: 677, y: 70, width: 158, height: 158), mouse: pointer, chosenPlace: chosen, livelyRight: true)
        for _ in 0..<400 {
            guard let place = SlimeWill.spot(in: world, using: &dice) else { continue }
            let there = CGRect(origin: place, size: body.size)
            guard assertCheck(ground.contains(there), "The avatar walks out of the screen"),
                  assertCheck(there.maxX <= ground.maxX - 150, "The avatar walks into the corner that opens something"),
                  assertCheck(hypot(there.midX - pointer.x, there.midY - pointer.y) > 210 && !(place.x < pointer.x && body.minX > pointer.x), "The avatar walks over the pointer"),
                  assertCheck(!chosen || abs(place.x - body.minX) <= 191, "The avatar leaves the place the person gave it") else { return 1 }
        }
    }
    let whims = (0..<600).map { _ in SlimeWill.whim(busy: false, using: &dice) }
    guard assertCheck(whims.contains(.walk) && whims.contains(.wander) && whims.contains(.dress) && whims.contains { if case .face = $0 { true } else { false } }, "At rest the avatar has no will of its own"),
          assertCheck((0..<50).allSatisfy { _ in Costume.leisure(on: Date(), besides: .santa) != .santa }, "The avatar changes into the same clothes") else { return 1 }
    let wishes: [(String, MirrorWish?)] = [
        ("Montre le miroir", .show), ("montre-moi ton monde miroir", .show), ("Montre-moi le miroir en plein écran", .full), ("Mets le miroir en plein écran.", .full), ("agrandis le miroir", .full),
        ("Show me the mirror in full screen", .full), ("show the mirror full screen", .full), ("réduis le miroir", .small), ("cache le miroir", .hide), ("close the mirror", .hide),
        ("montre-moi la lettre en plein écran", nil), ("écris une lettre qui dit montre le miroir en plein écran", nil), ("achète un miroir", nil)
    ]
    for (said, wish) in wishes { guard assertCheck(MirrorWish.read(said) == wish, "« \(said) » was not understood") else { return 1 } }
    let room = CGRect(x: 1512, y: 982, width: 1440, height: 900)
    guard assertCheck(OwnOffice.astray(CGRect(x: 1536, y: 1022, width: 1209, height: 748), on: room) == 982, "The places LibreOffice gives on the mirror screen are not put right"),
          assertCheck(OwnOffice.astray(CGRect(x: 200, y: 90, width: 1209, height: 748), on: room) == 0, "Places that are right were moved") else { return 1 }
    guard assertCheck([("key", "cmd+q"), ("key", "cmd+a cmd+q"), ("menu", "LibreOffice > Quit LibreOffice"), ("menu", "LibreOffice > Quitter LibreOffice"), ("press", "Quit")].allSatisfy { OwnOffice.leaves($0.0, $0.1) }, "LibreOffice could be closed the way that breaks it"),
          assertCheck(![("key", "cmd+s"), ("key", "return"), ("menu", "File > Save"), ("press", "Quite good"), ("press", "")].contains { OwnOffice.leaves($0.0, $0.1) }, "An ordinary order was taken for a way to quit") else { return 1 }

    let noon = Calendar.current.date(bySettingHour: 12, minute: 5, second: 0, of: Date())!
    func code(_ rows: [String], _ names: [String] = ["instagram"]) -> String { (try? Codes.pick(from: rows, names: names, now: noon)) ?? "-" }
    guard assertCheck(code(["Instagram, 482 913 is your Instagram code. Don't share it., 12:03"]) == "482913", "A code just received was not found"),
          assertCheck(Figures.read("fifty five point six two five") == "55.625" && Figures.read("fifteen point six two five + 40") == "15.625 + 40", "A number said in words was not read"),
          assertCheck(Figures.inTheirPoint("Livre\tPrix\nA\t12,50\nB\t1,409\nTotal\t=SUM(B2:B3)", ".") == "Livre\tPrix\nA\t12.50\nB\t1,409\nTotal\t=SUM(B2:B3)" && Figures.inTheirPoint("9.70", ",") == "9,70", "A price was not written the way of this Mac"),
          assertCheck(Figures.read("quinze virgule six deux cinq") == "15.625" && Figures.read("One more point about the plan") == "One more point about the plan" && Figures.read("1,409") == "1,409", "A sentence was taken for a number"),
          assertCheck(code(["Maman, on mange à 1230 ?, 12:04", "Instagram, Ton code est 48291, 12:01 PM"]) == "48291", "The right message was not chosen"),
          assertCheck(code(["Instagram, 482913 is your code, 09:10"]) == "-", "An old code was used"),
          assertCheck(code(["Instagram, 482913 is your code, Yesterday"]) == "-", "A code of yesterday was used"),
          assertCheck(code(["WhatsApp, Your code: 482-913, 12:04"]) == "-", "The code of another site was used"),
          assertCheck(code(["Shop, code 482913 to pay 25 EUR at Shop, 12:04"], ["shop"]) == "-", "A payment code was used"),
          assertCheck(code(["Instagram, appelle le 06 12 34 56 78, 12:04"]) == "-", "A phone number was taken for a code") else { return 1 }

    let state = SlimeStateModel(daemonURLString: daemonURL)
    let client = DaemonClient(baseURLString: daemonURL, stateModel: state)
    guard assertCheck(
        client.webSocketURL.absoluteString.hasSuffix("/ws?device=slime_macos"),
        "Unexpected WebSocket URL: \(client.webSocketURL.absoluteString)"
    ) else { return 1 }

    let legacyStatusJSON = """
    {
      "type": "status",
      "data": {
        "engine": {
          "state": "IDLE",
          "safe_mode": true,
          "dry_run": false,
          "backend": "chromium_headless",
          "emergency_stopped": false,
          "active_missions": 0
        },
        "metrics": { "ram_mb": 94.0 },
        "active_lanes": [],
        "pending_approvals": [],
        "results": []
      }
    }
    """

    let statusJSON = """
    {
      "type": "status",
      "data": {
        "engine": {
          "state": "EXECUTING",
          "safe_mode": true,
          "dry_run": false,
          "backend": "chromium_headless",
          "planner_mode": "llm_hybrid",
          "emergency_stopped": false,
          "active_missions": 3
        },
        "metrics": {
          "ram_mb": 148.5,
          "screencast_frames": 42,
          "screencast_damage_rects": 17
        },
        "active_lanes": [
          {
            "mission_id": "m_001",
            "lane_id": "lane_01",
            "objective": "Vérifier les messages WhatsApp",
            "state": "DISPATCHED",
            "target_resource": "conv:alpha"
          }
        ],
        "pending_approvals": [],
        "results": [],
        "world_mirror": {
          "mode": "multiprojection",
          "active_presences": [
            {
              "app_id": "app:messaging",
              "display_name": "Conversations",
              "kind": "messaging",
              "surface_id": "surf_1",
              "session_status": "connected",
              "object_count": 2,
              "verified_digest": "sha256:1234567890abcdef"
            },
            {
              "app_id": "app:crm_ops",
              "display_name": "CRM & Opérations",
              "kind": "crm",
              "surface_id": "surf_1",
              "session_status": "connected",
              "object_count": 1
            }
          ],
          "projections": [
            {
              "projection_id": "vproj_001",
              "mission_id": "m_001",
              "app_id": "app:messaging",
              "app_kind": "messaging",
              "app_label": "Conversations",
              "title": "Fil Projet Alpha",
              "resource_id": "conv:alpha",
              "status": "ACTIVE",
              "execution_mode": "PARALLEL_DISTINCT",
              "summary": "Lecture des 3 derniers messages",
              "verified_digest": "sha256:abcdef0123456789",
              "stale": false,
              "proof_confirmed": true
            },
            {
              "projection_id": "vproj_002",
              "mission_id": "m_002",
              "app_id": "app:crm_ops",
              "app_kind": "crm",
              "app_label": "CRM & Opérations",
              "title": "Budget Q4",
              "resource_id": "budget:main",
              "status": "ACTIVE",
              "execution_mode": "SERIALIZED_TEMPORAL_MUX",
              "summary": "Mise à jour en attente de verrou",
              "stale": false,
              "proof_confirmed": false
            },
            {
              "projection_id": "vproj_003",
              "mission_id": "m_003",
              "app_id": "app:documents",
              "app_kind": "document",
              "app_label": "Documents",
              "title": "Contrat Exclusif",
              "resource_id": "doc:contract",
              "status": "ACTIVE",
              "execution_mode": "EXCLUSIVE",
              "summary": "Édition exclusive de section",
              "stale": false,
              "proof_confirmed": false
            }
          ],
          "latest_creation": {
            "projection_id": "vproj_art_1",
            "mission_id": "m_art_1",
            "app_id": "app:creative_studio",
            "app_kind": "creative",
            "app_label": "Studio Créatif",
            "title": "Logo SSME Lumière",
            "resource_id": "creative:logo_1",
            "status": "CONFIRMED",
            "execution_mode": "PARALLEL_DISTINCT",
            "summary": "Logo PNG haute résolution vérifié",
            "artifact_path": "/tmp/ssme_logo.png",
            "preview_png_path": "/tmp/ssme_logo_preview.png",
            "artifact_kind": "logo",
            "verified_digest": "sha256:a1b2c3d4e5f60718293a4b5c",
            "proof_confirmed": true
          },
          "channels": {
            "active_channels": 3,
            "total_allocated": 6,
            "parallel_dispatches": 2,
            "serialized_dispatches": 1,
            "exclusive_dispatches": 1,
            "physical_cursor_hijacks": 0
          }
        },
        "identity": {
          "identity_did": "did:ssme:root_ed25519_demo01",
          "root_fingerprint": "f0e1d2c3b4a59687",
          "cloud_account_required": false,
          "paired_devices": [
            {
              "device_id": "dev_mac_01",
              "device_name": "MacBook Studio",
              "platform": "macos",
              "revoked": false
            },
            {
              "device_id": "dev_ios_02",
              "device_name": "iPhone Pro",
              "platform": "ios",
              "revoked": false
            }
          ]
        },
        "voice": {
          "stt_provider": "local_macos_speech_avfoundation",
          "tts_provider": "local_macos_speech_avfoundation",
          "cloud_realtime_voice_connected": false,
          "is_speaking": false,
          "is_listening": false,
          "turns_recorded": 4,
          "avg_e2e_ms": 182.4,
          "barge_in_count": 1,
          "avg_barge_in_ms": 6.2
        },
        "avatar_behavior": {
          "emotion": "focused",
          "intensity": 0.78,
          "vocal_tone": "focused_concise",
          "oval_mode": "multiprojection",
          "split_droplets": 3,
          "visible": true,
          "anchor": "bottom_right",
          "reason": "multi_mission_active:3"
        }
      }
    }
    """

    let approvalJSON = """
    {
      "type": "approval_prompt",
      "data": {
        "mission_id": "m_002",
        "objective": "Envoyer le compte-rendu à Sarah",
        "op_kind": "send_message",
        "target_resource": "conv:beta",
        "payload_preview": "Bonjour Sarah, voici la synthèse validée.",
        "speak": "Voulez-vous approuver l'envoi du message à Sarah ?"
      }
    }
    """

    let notificationJSON = """
    {
      "type": "notification",
      "data": {
        "id": "notif_001",
        "level": "success",
        "title": "Mission confirmée",
        "body": "Document mis à jour et vérifié par preuve cryptographique.",
        "speak": "C'est confirmé.",
        "mission_id": "m_001",
        "status": "CONFIRMED",
        "evidence_digest": "sha256:9f86d081884c7d659a2feaa0c55ad015",
        "timestamp": "2026-12-23T03:30:00Z"
      }
    }
    """

    let bargeInAckJSON = """
    {
      "type": "barge_in_ack",
      "data": {
        "latency_ms": 11.4,
        "interrupted_mission_ids": ["m_001"]
      }
    }
    """

    let ovalUpdateJSON = """
    {
      "type": "oval_update",
      "data": {
        "mode": "creation",
        "visible": true,
        "title": "Création vérifiée",
        "subtitle": "Logo vectoriel généré hors-écran",
        "projections": [
          {
            "id": "proj_art_1",
            "app_id": "app:creative",
            "app_kind": "creative",
            "app_label": "Création",
            "object_title": "Logo SSME Lumière",
            "status": "CONFIRMED",
            "execution_mode": "TRUE_PARALLEL",
            "preview_lines": ["Export PNG haute résolution", "Contraste vérifié"],
            "completed_steps": ["Esquisse vectorielle", "Rendu PNG"],
            "pending_steps": ["Livraison finale"],
            "evidence_digest": "sha256:a1b2c3d4e5f60718293a4b5c",
            "artifact_path": "/tmp/ssme_logo.png",
            "artifact_kind": "logo",
            "image_b64": "\(samplePngB64)"
          },
          {
            "id": "proj_crm_2",
            "app_id": "app:crm",
            "app_kind": "crm",
            "app_label": "CRM",
            "object_title": "Fiche Client Orion",
            "status": "ACTIVE",
            "execution_mode": "TEMPORAL_MUX",
            "preview_lines": ["Mise à jour statut opportunité"]
          }
        ]
      }
    }
    """

    let avatarBehaviorJSON = """
    {
      "type": "avatar_behavior",
      "data": {
        "emotion": "enthusiastic",
        "intensity": 0.91,
        "vocal_tone": "creative_engaged",
        "oval_mode": "creation",
        "split_droplets": 4,
        "visible": true,
        "anchor": "center_right",
        "reason": "digital_creation_active"
      }
    }
    """

    let uncertainStatusJSON = """
    {
      "type": "status",
      "data": {
        "engine": {
          "state": "UNCERTAIN",
          "safe_mode": true,
          "dry_run": false,
          "backend": "chromium_headless",
          "emergency_stopped": false,
          "active_missions": 0
        },
        "metrics": { "ram_mb": 120.0 },
        "active_lanes": [],
        "pending_approvals": [],
        "results": [
          {
            "mission_id": "m_003",
            "status": "UNCERTAIN",
            "objective": "Publier la facture",
            "reason": "Timeout réseau après envoi"
          }
        ]
      }
    }
    """

    let emergencyStatusJSON = """
    {
      "type": "status",
      "data": {
        "engine": {
          "state": "EMERGENCY_STOP",
          "safe_mode": true,
          "dry_run": true,
          "backend": "chromium_headless",
          "emergency_stopped": true,
          "active_missions": 0
        },
        "metrics": { "ram_mb": 98.2 },
        "active_lanes": [],
        "pending_approvals": [],
        "results": []
      }
    }
    """

    do {
        let legacyMsg = try DaemonMessageDecoder.decode(from: legacyStatusJSON)
        state.apply(legacyMsg)
        guard assertCheck(state.currentMood == .idle, "Expected IDLE mood on legacy payload") else { return 1 }
        guard assertCheck(state.effectiveSplitDroplets == 0, "Expected 0 fission droplets when idle") else { return 1 }

        let statusMsg = try DaemonMessageDecoder.decode(from: statusJSON)
        state.apply(statusMsg)
        guard assertCheck(state.currentMood == .executing, "Expected EXECUTING mood, got \(state.currentMood)") else { return 1 }
        guard assertCheck(state.activeMissionCount == 3, "Expected activeMissionCount == 3") else { return 1 }
        guard assertCheck(state.metrics.ramMb == 148.5, "Expected ram_mb == 148.5") else { return 1 }
        guard assertCheck(state.worldMirror?.mode == .multiprojection, "Expected world_mirror.mode == .multiprojection") else { return 1 }
        guard assertCheck(state.worldMirror?.activePresences.count == 2, "Expected 2 world_mirror active_presences") else { return 1 }
        guard assertCheck(state.worldMirror?.projections.count == 3, "Expected 3 world_mirror projections") else { return 1 }
        guard assertCheck(state.worldMirror?.projections[0].concurrencyBadgeLabel == "PARALLÈLE", "Expected PARALLÈLE pill") else { return 1 }
        guard assertCheck(state.worldMirror?.projections[1].concurrencyBadgeLabel == "SÉRIALISÉ", "Expected SÉRIALISÉ pill") else { return 1 }
        guard assertCheck(state.worldMirror?.projections[2].concurrencyBadgeLabel == "EXCLUSIF", "Expected EXCLUSIF pill") else { return 1 }
        guard assertCheck(state.worldMirror?.latestCreation?.previewPngPath == "/tmp/ssme_logo_preview.png", "Expected latest_creation.preview_png_path") else { return 1 }
        guard assertCheck(state.worldMirror?.channels?.activeChannels == 3, "Expected 3 active world_mirror channels") else { return 1 }
        guard assertCheck(state.identity?.identityDid == "did:ssme:root_ed25519_demo01", "Expected identity_did decoded") else { return 1 }
        guard assertCheck(state.identity?.pairedDeviceCount == 2, "Expected 2 paired devices") else { return 1 }
        guard assertCheck(state.voiceTelemetry?.sttProvider == "local_macos_speech_avfoundation", "Expected voice stt_provider decoded") else { return 1 }
        guard assertCheck(state.effectiveOvalMode == .multiprojection, "Expected effectiveOvalMode == .multiprojection") else { return 1 }
        guard assertCheck(state.effectiveSplitDroplets == 3, "Expected effectiveSplitDroplets == 3") else { return 1 }

        let approvalMsg = try DaemonMessageDecoder.decode(from: approvalJSON)
        state.apply(approvalMsg)
        guard assertCheck(state.currentMood == .approvalRequired, "Expected APPROVAL_REQUIRED mood, got \(state.currentMood)") else { return 1 }
        guard assertCheck(state.pendingApprovals.count == 1, "Expected 1 pending approval") else { return 1 }

        state.removePendingApproval(missionId: "m_002", opKind: "send_message")
        let notifMsg = try DaemonMessageDecoder.decode(from: notificationJSON)
        state.apply(notifMsg)
        guard assertCheck(state.currentMood == .confirmed, "Expected CONFIRMED mood burst, got \(state.currentMood)") else { return 1 }
        guard assertCheck(state.notifications.first?.shortDigest == "sha256:9f86d08188", "Expected formatted short digest") else { return 1 }

        let bargeMsg = try DaemonMessageDecoder.decode(from: bargeInAckJSON)
        state.apply(bargeMsg)
        guard assertCheck(state.lastBargeInLatencyMs == 11.4, "Expected barge-in latency 11.4") else { return 1 }

        let ovalMsg = try DaemonMessageDecoder.decode(from: ovalUpdateJSON)
        state.apply(ovalMsg)
        guard assertCheck(state.effectiveOvalMode == .creation, "Expected oval mode .creation, got \(state.effectiveOvalMode)") else { return 1 }
        guard assertCheck(state.ovalState.projections.count == 2, "Expected 2 projection cards") else { return 1 }
        guard assertCheck(state.ovalState.projections[0].concurrencyBadgeLabel == "PARALLÈLE", "Expected PARALLÈLE badge") else { return 1 }
        guard assertCheck(state.ovalState.projections[1].concurrencyBadgeLabel == "SÉRIALISÉ", "Expected SÉRIALISÉ badge") else { return 1 }
        guard assertCheck(state.ovalState.projections[0].decodedPreviewImage() != nil, "Expected valid NSImage decoded from image_b64") else { return 1 }
        guard assertCheck(state.ovalState.projections[0].shortDigest == "sha256:a1b2c3d4e5f6", "Expected projection short SHA-256 digest") else { return 1 }

        let behaviorMsg = try DaemonMessageDecoder.decode(from: avatarBehaviorJSON)
        state.apply(behaviorMsg)
        guard assertCheck(state.effectiveEmotion == .enthusiastic, "Expected .enthusiastic emotion, got \(state.effectiveEmotion)") else { return 1 }
        guard assertCheck(state.effectiveSplitDroplets == 4, "Expected 4 fission droplets, got \(state.effectiveSplitDroplets)") else { return 1 }
        guard assertCheck(state.requestedAnchor == "center_right", "Expected anchor center_right") else { return 1 }

        state.confirmedBurstUntil = nil
        let uncertainMsg = try DaemonMessageDecoder.decode(from: uncertainStatusJSON)
        state.apply(uncertainMsg)
        guard assertCheck(state.currentMood == .uncertain, "Expected UNCERTAIN mood, got \(state.currentMood)") else { return 1 }
        guard assertCheck(state.uncertainMissions.count == 1, "Expected 1 uncertain mission") else { return 1 }

        let emergencyMsg = try DaemonMessageDecoder.decode(from: emergencyStatusJSON)
        state.apply(emergencyMsg)
        guard assertCheck(state.currentMood == .emergencyStop, "Expected EMERGENCY_STOP mood, got \(state.currentMood)") else { return 1 }
        guard assertCheck(state.effectiveEmotion == .frozenStop, "Emergency stop must force .frozenStop emotion") else { return 1 }
        guard assertCheck(state.effectiveSplitDroplets == 0, "Emergency stop must collapse fission droplets to 0") else { return 1 }

        guard assertCheck(AvatarEmotion.allCases.count == 11, "Expected 11 AvatarEmotion cases, got \(AvatarEmotion.allCases.count)") else { return 1 }
        let emotionScenarios: [(AvatarEmotion, AvatarBehaviorSnapshot)] = [
            (.joy, AvatarBehaviorEngine.evaluate(engineState: "CELEBRATING", activeMissionCount: 0, pendingApprovals: 0, uncertainCount: 0, confidence: 0.96, userInteracting: true, lastNotificationLevel: "celebration")),
            (.enthusiasm, AvatarBehaviorEngine.evaluate(engineState: "EXECUTING", activeMissionCount: 3, pendingApprovals: 0, uncertainCount: 0, confidence: 0.94, userInteracting: false, lastNotificationLevel: nil)),
            (.curiosity, AvatarBehaviorEngine.evaluate(engineState: "LISTENING", activeMissionCount: 0, pendingApprovals: 0, uncertainCount: 0, confidence: 0.90, userInteracting: true, lastNotificationLevel: nil)),
            (.concentration, AvatarBehaviorEngine.evaluate(engineState: "EXECUTING", activeMissionCount: 1, pendingApprovals: 0, uncertainCount: 0, confidence: 0.88, userInteracting: false, lastNotificationLevel: nil, isOvalVisible: true)),
            (.hesitation, AvatarBehaviorEngine.evaluate(engineState: "UNCERTAIN", activeMissionCount: 0, pendingApprovals: 0, uncertainCount: 1, confidence: 0.65, userInteracting: false, lastNotificationLevel: nil)),
            (.surprise, AvatarBehaviorEngine.evaluate(engineState: "BARGE_IN", activeMissionCount: 0, pendingApprovals: 0, uncertainCount: 0, confidence: 0.90, userInteracting: true, lastNotificationLevel: "surprise")),
            (.obstacleFrustration, AvatarBehaviorEngine.evaluate(engineState: "FAILED", activeMissionCount: 0, pendingApprovals: 0, uncertainCount: 0, confidence: 0.80, userInteracting: false, lastNotificationLevel: "error")),
            (.calm, AvatarBehaviorEngine.evaluate(engineState: "IDLE", activeMissionCount: 0, pendingApprovals: 0, uncertainCount: 0, confidence: 0.95, userInteracting: false, lastNotificationLevel: nil)),
            (.satisfaction, AvatarBehaviorEngine.evaluate(engineState: "CONFIRMED", activeMissionCount: 0, pendingApprovals: 0, uncertainCount: 0, confidence: 0.96, userInteracting: false, lastNotificationLevel: "success")),
            (.riskConcern, AvatarBehaviorEngine.evaluate(engineState: "APPROVAL_REQUIRED", activeMissionCount: 1, pendingApprovals: 1, uncertainCount: 0, confidence: 0.90, userInteracting: false, lastNotificationLevel: "warning")),
            (.ambiguityConfusion, AvatarBehaviorEngine.evaluate(engineState: "AMBIGUOUS", activeMissionCount: 0, pendingApprovals: 0, uncertainCount: 0, confidence: 0.30, userInteracting: true, lastNotificationLevel: nil))
        ]
        var coveredEmotions = Set<AvatarEmotion>()
        for (expected, snap) in emotionScenarios {
            guard assertCheck(snap.emotion == expected, "AvatarBehaviorEngine expected \(expected), got \(snap.emotion)") else { return 1 }
            coveredEmotions.insert(snap.emotion)
        }
        guard assertCheck(coveredEmotions.count == 11, "Expected all 11 AvatarEmotions covered, got \(coveredEmotions.count)") else { return 1 }
        guard assertCheck(
            emotionScenarios.first(where: { $0.0 == .riskConcern })?.1.parameters.pseudopodGesture == .shielding,
            "Expected riskConcern pseudopodGesture == .shielding"
        ) else { return 1 }
        guard assertCheck(
            emotionScenarios.first(where: { $0.0 == .concentration })?.1.parameters.pseudopodGesture == .pointingTowardOval,
            "Expected concentration with oval visible to use .pointingTowardOval"
        ) else { return 1 }

        guard assertCheck(AvatarBehaviorEngine.fissionDropletCount(activeMissionCount: 0) == 0, "Idle fission droplet count must be 0") else { return 1 }
        guard assertCheck(AvatarBehaviorEngine.fissionDropletCount(activeMissionCount: 1) == 0, "Single mission fission droplet count must be 0") else { return 1 }
        guard assertCheck(AvatarBehaviorEngine.fissionDropletCount(activeMissionCount: 2) == 2, "2 active missions must yield 2 fission droplets") else { return 1 }
        guard assertCheck(AvatarBehaviorEngine.fissionDropletCount(activeMissionCount: 9) == 6, "9 active missions must cap fission droplets at 6") else { return 1 }
        guard assertCheck(AvatarBehaviorEngine.fissionDropletCount(activeMissionCount: 4, isFrozen: true) == 0, "Frozen state must collapse fission droplets to 0") else { return 1 }
        let droplets = AvatarBehaviorEngine.computeFissionDroplets(count: 4, spread: 1.0, time: 1.5)
        guard assertCheck(droplets.count == 4, "Expected 4 computed FissionDroplet instances") else { return 1 }
        let gazeLeft = AvatarBehaviorEngine.computeGazeOffset(isOvalVisible: true, ovalIsOnLeft: true, isFrozen: false, emotion: .concentration, time: 0.0)
        guard assertCheck(gazeLeft.x < 0, "Expected directional gaze toward left oval (x < 0)") else { return 1 }

        guard assertCheck(OvalMode.allCases.count == 7, "Expected 7 OvalMode cases, got \(OvalMode.allCases.count)") else { return 1 }
        var ovalViews: [GlassStageView] = []
        for mode in OvalMode.allCases {
            if mode == .discretion {
                state.ovalManualOverrideMode = .discretion
            } else if mode == .presence {
                state.ovalManualOverrideMode = nil
                state.worldMirror = WorldMirrorState(mode: .presence)
                state.ovalState = .emptyPresence
            } else {
                state.ovalManualOverrideMode = mode
            }
            guard assertCheck(state.effectiveOvalMode == mode, "Expected OvalMode transition to \(mode), got \(state.effectiveOvalMode)") else { return 1 }
            ovalViews.append(GlassStageView(state: state))
        }
        guard assertCheck(ovalViews.count == 7, "Failed to instantiate the oval in all 7 modes") else { return 1 }

        var slimeViews: [AnimeSlimeView] = []
        for emotion in AvatarEmotion.allCases {
            slimeViews.append(AnimeSlimeView(state: state, previewAvatarEmotionOverride: emotion))
        }
        for legacyEmotion in SlimeEmotion.allCases {
            slimeViews.append(AnimeSlimeView(state: state, previewEmotionOverride: legacyEmotion))
        }
        guard assertCheck(slimeViews.count == 22, "Failed to instantiate AnimeSlimeView across all emotions") else { return 1 }

        let liveJSON = """
        {"type":"live_view","data":{"visible":true,"mission_id":"m_9","title":"Écrire à Marc","app_label":"WhatsApp",
        "url":"https://web.whatsapp.com","state":"RUNNING","in_user_hands":true,"image_b64":"\(samplePngB64)"}}
        """
        guard case .liveView(let livePayload) = try DaemonMessageDecoder.decode(from: liveJSON) else {
            return assertCheck(false, "Expected a live_view message") ? 0 : 1
        }
        guard assertCheck(livePayload.inUserHands && livePayload.stateLabel == tr("You have control"), "Expected the user to have the hand") else { return 1 }
        let hidden = try DaemonMessageDecoder.decode(from: "{\"type\":\"live_view\",\"data\":{\"visible\":false}}")
        guard case .liveView(let hiddenPayload) = hidden, assertCheck(!hiddenPayload.visible, "Expected a hidden view") else { return 1 }
        let corner = MirrorSurfaceView.pagePoint(CGPoint(x: 0, y: 500), in: CGRect(x: 0, y: 0, width: 800, height: 500))
        let middle = MirrorSurfaceView.pagePoint(CGPoint(x: 400, y: 250), in: CGRect(x: 0, y: 0, width: 800, height: 500))
        guard assertCheck(corner == .zero && middle == CGPoint(x: 640, y: 400), "Expected view points to map to page points") else { return 1 }

        let drawJSON = """
        {"type":"draw","data":{"clear":true,"shapes":[
        {"kind":"ellipse","points":[[400,300],[600,620]],"text":"","color":"#FF5577","width":6,"filled":false},
        {"kind":"text","points":[[420,650]],"text":"Bonjour","color":"#4FD8FF","width":5,"filled":false}]}}
        """
        guard case .draw(let drawPayload) = try DaemonMessageDecoder.decode(from: drawJSON) else {
            return assertCheck(false, "Expected a draw message") ? 0 : 1
        }
        let circle = ScreenDrawingController.path(for: drawPayload.shapes[0], in: CGSize(width: 1600, height: 1000))
        guard assertCheck(circle?.boundingBox == CGRect(x: 640, y: 380, width: 320, height: 320), "Expected a round circle on a 16:10 screen") else { return 1 }

        guard assertCheck(GelRenderer.shared != nil, "Expected the gel renderer to compile on this Mac") else { return 1 }
        for moment in SlimeMoment.allCases {
            for prop in moment.act.props {
                guard assertCheck(NSImage(systemSymbolName: prop.symbol, accessibilityDescription: nil) != nil, "Missing symbol \(prop.symbol)") else { return 1 }
            }
        }
        let told = try DaemonMessageDecoder.decode(from: "{\"type\":\"avatar_behavior\",\"data\":{\"emotion\":\"focused\",\"activity\":\"drawing\"}}")
        state.engine = .defaultIdle
        state.isConnected = true
        state.apply(told)
        guard assertCheck(state.avatarBehavior.activity == "drawing", "Expected the activity to be decoded") else { return 1 }

        _ = (ovalViews, slimeViews)
    } catch {
        fputs("SSMESlime smoke-test FAILED with decoding error: \(error)\n", stderr)
        return 1
    }

    print("SSMESlime smoke-test PASSED")
    return 0
}

@MainActor
func filmLife(into root: URL) {
    guard let gel = GelRenderer.shared else { return }
    let actor = SlimeActor(), pose = SlimePose()
    let there = SlimeRoute(from: CGPoint(x: 40, y: 0), to: CGPoint(x: 440, y: 0)), turnsAt = 3 * SlimeRoute.beat
    let back = SlimeRoute(from: there.step(at: turnsAt).place, to: CGPoint(x: 60, y: 0)), stops = turnsAt + 1.3, ends = stops + back.seconds
    var shots: [(Double, CGPoint, SlimeUniforms, Costume)] = [], clock = 0.0
    actor.play(.calm, at: 100)
    for _ in 0..<90 { _ = actor.step(at: 100 - 1.5 + clock); clock += 1.0 / 60 }
    clock = 0
    while clock < ends + 0.6 {
        let time = 100 + clock, walking = clock < turnsAt || clock > stops && clock < ends
        let step = clock < stops ? there.step(at: min(clock, turnsAt)) : back.step(at: clock - stops)
        SlimeGait.shared.way = walking ? (clock < stops ? there.way : back.way) : 0
        SlimeGait.shared.press = walking ? step.press : 0
        SlimeGait.shared.lift = walking ? step.lift : 0
        actor.play(clock > turnsAt && clock < stops ? .thinking : clock > ends ? .hello : .calm, at: time)
        let slime = actor.step(at: time)
        if shots.isEmpty || clock - shots[shots.count - 1].0 > 0.105 { shots.append((clock, step.place, slime, clock < stops ? .santa : .scarf)) }
        clock += 1.0 / 60
    }
    SlimeGait.shared.rest()
    let side: CGFloat = 158, rows = 4, wide: CGFloat = 1500, high = CGFloat(rows) * 190
    let film = ImageRenderer(content: ZStack(alignment: .topLeading) {
        Color(white: 0.95)
        ForEach(shots.indices, id: \.self) { index in
            let shot = shots[index], column = index % 9, row = index / 9
            if row < rows, let image = gel.picture(shot.2, size: 316)?.image {
                ZStack {
                    Image(decorative: image, scale: 2)
                    CostumeView(costume: shot.3, pose: { pose.body = shot.2.body; pose.turn = shot.2.look.x; let now = SlimePose(); now.body = shot.2.body; now.turn = shot.2.look.x; return now }(), still: true).frame(width: 188, height: 188).scaleEffect(side / 188)
                    Text(String(format: "%.1f s  x %d", shot.0, Int(shot.1.x))).font(.system(size: 10)).foregroundStyle(.gray).offset(y: 84)
                }
                .frame(width: side, height: 180)
                .offset(x: CGFloat(column) * 165 + 6, y: CGFloat(row) * 190 + 14 - shot.1.y)
            }
        }
    }.frame(width: wide, height: high))
    film.scale = 1
    if let made = film.cgImage { try? NSBitmapImageRep(cgImage: made).representation(using: .png, properties: [:])?.write(to: root.appendingPathComponent("vie.png")) }
}

@MainActor
func render(folder: String) -> Int32 {
    let root = URL(fileURLWithPath: folder)
    func message(_ name: String) -> DaemonMessage? {
        (try? Data(contentsOf: root.appendingPathComponent(name))).flatMap { try? DaemonMessageDecoder.decode(from: $0) }
    }
    if let gel = GelRenderer.shared {
        for moment in SlimeMoment.allCases {
            let actor = SlimeActor()
            var pose = SlimeUniforms()
            actor.play(moment, at: 100)
            for tick in 0..<110 { pose = actor.step(at: 100 + Double(tick) / 60) }
            if let image = gel.picture(pose, size: 376)?.image {
                try? NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])?.write(to: root.appendingPathComponent("slime_\(moment.rawValue).png"))
            }
        }
    }
    if let gel = GelRenderer.shared {
        for (name, dye) in [("numbers", SIMD4<Float>(0.20, 0.78, 0.35, 0.9)), ("pages", SIMD4<Float>(1.0, 0.58, 0.10, 0.9)), ("notes", SIMD4<Float>(1.0, 0.80, 0.18, 0.9)), ("music", SIMD4<Float>(0.98, 0.24, 0.38, 0.9)), ("mail", SIMD4<Float>(0.16, 0.55, 1.0, 0.9))] {
            let actor = SlimeActor()
            var pose = SlimeUniforms()
            actor.dye = dye
            actor.play(.writing, at: 100)
            for tick in 0..<160 { pose = actor.step(at: 100 + Double(tick) / 60) }
            if let image = gel.picture(pose, size: 376)?.image {
                try? NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])?.write(to: root.appendingPathComponent("dye_\(name).png"))
            }
        }
    }
    if let gel = GelRenderer.shared {
        for costume in Costume.allCases {
            let actor = SlimeActor(), pose = SlimePose()
            var slime = SlimeUniforms()
            actor.play(costume == .detective ? .searching : .writing, at: 100)
            for tick in 0..<160 { slime = actor.step(at: 100 + Double(tick) / 60) }
            pose.body = slime.body
            pose.turn = slime.look.x
            guard let image = gel.picture(slime, size: 376)?.image else { continue }
            let dressed = ImageRenderer(content: ZStack {
                Image(decorative: image, scale: 2)
                CostumeView(costume: costume, pose: pose, still: true).frame(width: 188, height: 188)
            }.frame(width: 188, height: 188))
            dressed.scale = 2
            if let made = dressed.cgImage { try? NSBitmapImageRep(cgImage: made).representation(using: .png, properties: [:])?.write(to: root.appendingPathComponent("habit_\(costume.rawValue).png")) }
        }
    }
    filmLife(into: root)
    if case .draw(let payload)? = message("draw.json") {
        let drawing = ScreenDrawingController()
        drawing.fill(payload)
        if let image = drawing.snapshot() {
            try? NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])?.write(to: root.appendingPathComponent("draw.png"))
        }
    }
    return 0
}

@MainActor
func checkVoice() async {
    let speaker = Speaker()
    speaker.volume = 0
    speaker.say("D'accord, je m'en occupe. Je regarde la page de Dakar.")
    try? await Task.sleep(nanoseconds: 300_000_000)
    speaker.say("J'ai besoin de ton accord pour envoyer le message à Marie.")
    try? await Task.sleep(nanoseconds: 300_000_000)
    speaker.say("C'est fait ! La ville compte un million cinquante-six mille habitants.")
    let limit = Date().addingTimeInterval(40)
    repeat { try? await Task.sleep(nanoseconds: 50_000_000) } while speaker.isSpeaking && Date() < limit
    let whole = speaker.trace
    speaker.say("Cette phrase sera interrompue par la personne au beau milieu, ce qui doit être immédiat.")
    try? await Task.sleep(nanoseconds: 900_000_000)
    let before = CACurrentMediaTime()
    speaker.hush()
    let stop = (CACurrentMediaTime() - before) * 1000
    print("phrases demandées \(whole.asked), commencées \(whole.started), finies \(whole.finished), coupées \(whole.cut)")
    print("premier son \(Int(whole.firstSound.first ?? -1)) ms, silences \(whole.pauses.map { Int($0) }) ms, arrêt sur demande \(String(format: "%.1f", stop)) ms")
}

@MainActor
func preview(folder: String) async {
    typealias Shoot = @convention(c) (CGRect, CFArray, UInt32) -> Unmanaged<CGImage>?
    guard let symbol = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "CGWindowListCreateImageFromArray") else { return }
    let shoot = unsafeBitCast(symbol, to: Shoot.self), root = URL(fileURLWithPath: folder)
    func message(_ name: String) -> DaemonMessage? {
        (try? Data(contentsOf: root.appendingPathComponent(name))).flatMap { try? DaemonMessageDecoder.decode(from: $0) }
    }
    let state = SlimeStateModel()
    state.isConnected = true
    let place = NSRect(x: 300, y: 160, width: 440, height: 660)
    let back = FloatingSlimePanel(contentRect: place)
    let scene = NSImageView(frame: NSRect(origin: .zero, size: place.size))
    scene.image = NSImage(contentsOf: root.appendingPathComponent("back.png"))
    scene.imageScaling = .scaleAxesIndependently
    back.contentView = scene
    back.orderFrontRegardless()
    let panel = FloatingSlimePanel(contentRect: place)
    panel.contentView = NSHostingView(rootView: GlassStageView(state: state))
    panel.orderFrontRegardless()
    func take(_ name: String) async {
        try? await Task.sleep(nanoseconds: 1_150_000_000)
        var ids: [UnsafeRawPointer?] = [panel, back].map { UnsafeRawPointer(bitPattern: UInt($0.windowNumber)) }
        guard let list = CFArrayCreate(nil, &ids, ids.count, nil), let image = shoot(.null, list, 1)?.takeRetainedValue() else { return print("sans image", name) }
        try? NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])?.write(to: root.appendingPathComponent("glass_\(name).png"))
    }
    if let status = message("status_many.json") { state.apply(status) }
    if let frame = message("oval_frame.json") { state.apply(frame) }
    await take("work")
    try? await Task.sleep(nanoseconds: 2_800_000_000)
    await take("bead")
    state.isOvalOpen = true
    await take("details")
    state.isOvalOpen = false
    state.isListening = true
    state.audioLevel = 0.55
    state.liveTranscript = "Cherche combien d'habitants a Dakar et écris-le à Marie"
    await take("listening")
    state.isListening = false
    state.isWhisperOpen = true
    await take("typing")
    state.isWhisperOpen = false
    if let ask = message("status_approval.json") { state.apply(ask) }
    await take("approval")
    if let status = message("status_many.json") { state.apply(status) }
    state.apply(.notification(DaemonNotification(level: "success", title: "Population de Dakar", body: "La ville de Dakar compte 1 056 009 habitants.", status: "CONFIRMED")))
    await take("done")
}

@MainActor
func previewView(folder: String) async {
    typealias Shoot = @convention(c) (CGRect, CFArray, UInt32) -> Unmanaged<CGImage>?
    guard let symbol = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "CGWindowListCreateImageFromArray") else { return }
    let shoot = unsafeBitCast(symbol, to: Shoot.self), root = URL(fileURLWithPath: folder)
    guard let data = try? Data(contentsOf: root.appendingPathComponent("live_view.json")),
          case .liveView(let payload)? = try? DaemonMessageDecoder.decode(from: data) else { return print("live_view.json manque") }
    let below = NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.desktopWindow)) - 2)
    let place = NSScreen.main?.frame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
    let back = FloatingSlimePanel(contentRect: place)
    let scene = NSImageView(frame: NSRect(origin: .zero, size: place.size))
    scene.image = NSImage(contentsOf: root.appendingPathComponent("back.png"))
    scene.imageScaling = .scaleAxesIndependently
    back.contentView = scene
    back.level = below
    back.orderFrontRegardless()
    let view = LiveViewPanelController()
    view.panel.level = NSWindow.Level(rawValue: below.rawValue + 1)
    view.apply(payload)
    for name in ["view_floating", "view_full"] {
        if name == "view_full" { view.toggleFull() }
        try? await Task.sleep(nanoseconds: 1_400_000_000)
        var ids: [UnsafeRawPointer?] = [view.panel, back].map { UnsafeRawPointer(bitPattern: UInt($0.windowNumber)) }
        guard let list = CFArrayCreate(nil, &ids, ids.count, nil), let image = shoot(.null, list, 1)?.takeRetainedValue() else { continue }
        try? NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])?.write(to: root.appendingPathComponent("\(name).png"))
    }
}

@MainActor
func previewSlime(folder: String) async {
    typealias Shoot = @convention(c) (CGRect, CFArray, UInt32) -> Unmanaged<CGImage>?
    guard let symbol = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "CGWindowListCreateImageFromArray") else { return }
    let shoot = unsafeBitCast(symbol, to: Shoot.self), root = URL(fileURLWithPath: folder)
    func icon(_ path: String, _ tint: Color) -> Belly {
        .holding(Swallowed(key: path, picture: NSWorkspace.shared.icon(forFile: path), symbol: "globe", tint: tint))
    }
    let blue = Color(red: 0.36, green: 0.74, blue: 1.0), sun = Color(red: 1, green: 0.72, blue: 0.3)
    let web = Belly.holding(Swallowed(key: "web", picture: nil, symbol: "globe", tint: blue))
    let shows: [(SlimeMoment, Belly, Double)] = [
        (.calm, .empty, 0), (.listening, .voice, 0.15), (.listening, .voice, 0.85), (.speaking, .voice, 0.5), (.thinking, .thought, 0),
        (.searching, web, 0), (.reading, icon("/System/Applications/TextEdit.app", blue), 0), (.writing, icon("/System/Applications/Calculator.app", sun), 0),
        (.drawing, .empty, 0), (.success, .empty, 0)
    ]
    let below = NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.desktopWindow)) - 2)
    let panel = FloatingSlimePanel(contentRect: NSRect(x: 60, y: 120, width: 1050, height: 440))
    let side = AnimeSlimeView.canvasSize
    panel.contentView = NSHostingView(
        rootView: LazyVGrid(columns: Array(repeating: GridItem(.fixed(side + 40)), count: 5), spacing: 24) {
            ForEach(shows.indices, id: \.self) { index in
                LivingSlimeView(moment: shows[index].0, voice: shows[index].2, belly: shows[index].1, side: side).frame(width: side, height: side)
            }
        }
        .frame(width: 1050, height: 440)
        .background(LinearGradient(colors: [Color(white: 0.96), Color(white: 0.96), Color(white: 0.10), Color(white: 0.10)], startPoint: .leading, endPoint: .trailing))
    )
    panel.level = below
    panel.orderFrontRegardless()
    try? await Task.sleep(nanoseconds: 2_600_000_000)
    var ids: [UnsafeRawPointer?] = [UnsafeRawPointer(bitPattern: UInt(panel.windowNumber))]
    guard let list = CFArrayCreate(nil, &ids, ids.count, nil), let image = shoot(.null, list, 1)?.takeRetainedValue() else { return print("sans image") }
    try? NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])?.write(to: root.appendingPathComponent("slime_belly.png"))
}

@MainActor func previewColours(_ folder: String) async {
    typealias Shoot = @convention(c) (CGRect, CFArray, UInt32) -> Unmanaged<CGImage>?
    guard let symbol = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "CGWindowListCreateImageFromArray") else { return }
    let shoot = unsafeBitCast(symbol, to: Shoot.self), root = URL(fileURLWithPath: folder), side: CGFloat = 188
    let raw = (try? Data(contentsOf: root.appendingPathComponent("colours.json"))) ?? Data()
    let rows = (try? JSONDecoder().decode([[String]].self, from: raw)) ?? []
    let panel = FloatingSlimePanel(contentRect: NSRect(x: 60, y: 120, width: 1180, height: 460))
    panel.contentView = NSHostingView(
        rootView: LazyVGrid(columns: Array(repeating: GridItem(.fixed(side)), count: 6), spacing: 10) {
            ForEach(rows.indices, id: \.self) { index in
                VStack(spacing: 2) {
                    LivingSlimeView(moment: index % 3 == 2 ? .speaking : .searching, voice: 0.3, belly: index % 3 == 2 ? .voice : .holding(Swallowed(key: rows[index][0], picture: NSWorkspace.shared.icon(forFile: rows[index][2]), symbol: "globe", tint: Color(hex: rows[index][1]) ?? .blue)), side: side, worn: SlimeStateModel.vivid(rows[index][1])).frame(width: side, height: side)
                    Text(rows[index][0]).font(.system(size: 13, weight: .medium)).foregroundStyle(.gray)
                }
            }
        }
        .frame(width: 1180, height: 460)
        .background(LinearGradient(colors: [Color(white: 0.95), Color(white: 0.95), Color(white: 0.12), Color(white: 0.12)], startPoint: .leading, endPoint: .trailing))
    )
    panel.level = NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.desktopWindow)) - 2)
    panel.orderFrontRegardless()
    try? await Task.sleep(nanoseconds: 3_000_000_000)
    var ids: [UnsafeRawPointer?] = [UnsafeRawPointer(bitPattern: UInt(panel.windowNumber))]
    guard let list = CFArrayCreate(nil, &ids, ids.count, nil), let image = shoot(.null, list, 1)?.takeRetainedValue() else { return }
    try? NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])?.write(to: root.appendingPathComponent("colours.png"))
}

@MainActor
func previewLife(_ folder: String) async {
    let root = URL(fileURLWithPath: folder)
    try? FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
    let state = SlimeStateModel(daemonURLString: "http://127.0.0.1:1")
    state.isConnected = true
    state.isAvatarVisible = true
    let free = NSScreen.screens.first?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 860), side = AnimeSlimeView.canvasSize
    let panel = FloatingSlimePanel(contentRect: NSRect(x: free.maxX - side - 160, y: free.minY + 10, width: side, height: side))
    panel.contentView = NSHostingView(rootView: LifeStage(state: state))
    panel.orderFrontRegardless()
    let place = panel.frame
    let life = SlimeLife(state: state, body: SlimeLife.Body(
        here: { panel.frame }, put: { panel.setFrameOrigin($0) },
        world: { SlimeWorld(free: free, here: panel.frame, home: NSRect(x: free.midX - side / 2, y: free.minY, width: side, height: side), mouse: CGPoint(x: free.midX, y: free.maxY), livelyRight: true) },
        busy: { false }, alone: { 0 }, allowed: { true }, settled: {}
    ))
    life.quickly = true
    state.refreshMoment()
    life.begin()
    typealias Shoot = @convention(c) (CGRect, CFArray, UInt32) -> Unmanaged<CGImage>?
    let library = dlopen("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics", RTLD_NOW)
    let shoot = dlsym(library, "CGWindowListCreateImageFromArray").map { unsafeBitCast($0, to: Shoot.self) }
    let seconds = Double(CommandLine.arguments.last ?? "") ?? 20, start = Date()
    var count = 0, seen: Set<String> = []
    life.walk(to: CGPoint(x: free.midX, y: free.minY + 20))
    while Date().timeIntervalSince(start) < seconds {
        try? await Task.sleep(nanoseconds: 90_000_000)
        let now = String(format: "%5.2f", Date().timeIntervalSince(start))
        print("\(now) x=\(Int(panel.frame.minX)) y=\(Int(panel.frame.minY - free.minY)) \(life.isWalking ? "marche" : "arrêt") \(state.moment.rawValue) \(state.costume.rawValue)")
        seen.insert(state.costume.rawValue)
        guard count < 60 || count % 6 == 0 else { count += 1; continue }
        var ids: [UnsafeRawPointer?] = [UnsafeRawPointer(bitPattern: UInt(panel.windowNumber))]
        if let shoot, let list = CFArrayCreate(nil, &ids, 1, nil), let image = shoot(.null, list, 1)?.takeRetainedValue() {
            try? NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])?.write(to: root.appendingPathComponent(String(format: "vie_%03d_%d.png", count, Int(panel.frame.minX))))
        }
        count += 1
    }
    print("parti de \(Int(place.minX)), \(life.walks) déplacements, habits : \(seen.sorted().joined(separator: ", "))")
}

struct LifeStage: View {
    @ObservedObject var state: SlimeStateModel

    var body: some View {
        LivingSlimeView(moment: state.moment, poke: state.bounceImpulseTime, side: AnimeSlimeView.canvasSize, costume: state.costume)
            .frame(width: AnimeSlimeView.canvasSize, height: AnimeSlimeView.canvasSize)
    }
}

for (flag, show) in [("--preview", preview), ("--preview-life", previewLife), ("--preview-view", previewView), ("--preview-slime", previewSlime), ("--preview-colours", previewColours), ("--preview-mirror", { folder in await LiveViewPanelController().rehearse(faces: folder) })] {
    guard let index = CommandLine.arguments.firstIndex(of: flag), index + 1 < CommandLine.arguments.count else { continue }
    let folder = CommandLine.arguments[index + 1]
    NSApplication.shared.setActivationPolicy(.accessory)
    Task { @MainActor in
        await show(folder)
        exit(0)
    }
    NSApplication.shared.run()
}

@available(macOS 26.0, *)
func checkEar(_ path: String) async throws {
    let started = Date()
    print("français installé:", await Ear.isReady("fr-FR"))
    let ear = try await Ear.open("fr-FR") { text, final in
        print(String(format: "%5.2f s", Date().timeIntervalSince(started)), final ? "|" : "…", text)
    }
    let file = try AVAudioFile(forReading: URL(fileURLWithPath: path))
    while file.framePosition < file.length {
        guard let buffer = AVAudioPCMBuffer(pcmFormat: file.processingFormat, frameCapacity: 1600) else { break }
        try file.read(into: buffer, frameCount: 1600)
        if buffer.frameLength == 0 { break }
        ear.take(buffer)
        try await Task.sleep(nanoseconds: UInt64(Double(buffer.frameLength) / file.processingFormat.sampleRate * 1_000_000_000))
    }
    print(String(format: "%5.2f s", Date().timeIntervalSince(started)), "fin de la phrase")
    await ear.settle()
    try await Task.sleep(nanoseconds: 300_000_000)
}

if let index = CommandLine.arguments.firstIndex(of: "--check-ear"), index + 1 < CommandLine.arguments.count {
    let path = CommandLine.arguments[index + 1]
    setvbuf(stdout, nil, _IONBF, 0)
    Task {
        if #available(macOS 26.0, *) { do { try await checkEar(path) } catch { print("échec:", error) } }
        exit(0)
    }
    RunLoop.main.run()
}

if let index = CommandLine.arguments.firstIndex(of: "--find-app"), index + 1 < CommandLine.arguments.count {
    let names = CommandLine.arguments[(index + 1)...]
    Task { @MainActor in
        let hand = AppHand()
        for name in names { print(name, "→", await hand.run(name == "list" ? ["do": "list"] : ["do": "find", "app": name])) }
        exit(0)
    }
    RunLoop.main.run()
}

@MainActor func tryTheFence() async -> Int32 {
    guard CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: CGEventType(rawValue: ~0)!) > 1.5, let home = CGEvent(source: nil)?.location else {
        print("the person is using the mouse: not tried")
        return 2
    }
    let stage = MirrorScreen()
    guard let room = await stage.open() else { return 1 }
    var worst = 0.0
    for _ in 0..<3 {
        CGWarpMouseCursorPosition(CGPoint(x: room.midX, y: room.midY))
        let began = Date()
        while let here = CGEvent(source: nil)?.location, room.contains(here), Date().timeIntervalSince(began) < 3 { try? await Task.sleep(nanoseconds: 2_000_000) }
        worst = max(worst, Date().timeIntervalSince(began))
        try? await Task.sleep(nanoseconds: 120_000_000)
    }
    CGWarpMouseCursorPosition(home)
    let moved = stage.push(to: CGPoint(x: -MirrorScreen.size.width, y: 0))
    try? await Task.sleep(nanoseconds: 1_600_000_000)
    let back = stage.frame?.origin == room.origin
    stage.close()
    print(String(format: "pointer back in %.0f ms at worst, screen pushed %@, back in its corner %@", worst * 1000, moved ? "yes" : "no", back ? "yes" : "no"))
    return worst < 0.5 && back ? 0 : 1
}

if CommandLine.arguments.contains("--try-fence") {
    let app = NSApplication.shared
    app.setActivationPolicy(.prohibited)
    Task { @MainActor in exit(await tryTheFence()) }
    app.run()
}

if let index = CommandLine.arguments.firstIndex(where: { ["--film-mirror", "--film-window"].contains($0) }) {
    let words = Array(CommandLine.arguments[index...]), app = NSApplication.shared
    app.setActivationPolicy(.prohibited)
    Task { @MainActor in
        guard words.count > (words[0] == "--film-window" ? 3 : 2), let seconds = Double(words.last ?? "") else { exit(2) }
        exit(words[0] == "--film-mirror" ? await Filmer.mirror(to: words[1], seconds: seconds) : await Filmer.window(of: words[1], to: words[2], seconds: seconds))
    }
    app.run()
}

if CommandLine.arguments.contains("--keep-mirror") {
    let app = NSApplication.shared
    app.setActivationPolicy(.prohibited)
    Task { @MainActor in await MirrorScreen.keep() }
    app.run()
}

if let index = CommandLine.arguments.firstIndex(of: "--mirror-trial") {
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    let folder = index + 1 < CommandLine.arguments.count ? CommandLine.arguments[index + 1] : ""
    Task { @MainActor in exit(await MirrorTrial().run(folder: folder)) }
    app.run()
}

if CommandLine.arguments.contains("--quiet-hand") {
    let quiet: Set<String> = ["sketch", "list", "find", "state", "inspect", "install", "move_app", "remove_app"]
    let shelf = ProcessInfo.processInfo.environment["SSME_SHELF"]
    Task.detached {
        while let line = readLine() {
            guard let order = (try? JSONSerialization.jsonObject(with: Data(line.utf8))) as? [String: Any] else { continue }
            let allowed = quiet.contains(order["do"] as? String ?? "")
            let bytes = Data(line.utf8)
            let answer = await Task { @MainActor () -> Data in
                let order = (try? JSONSerialization.jsonObject(with: bytes)) as? [String: Any] ?? [:]
                let told = allowed ? await AppHand(shelf: shelf).run(order) : ["ok": false, "why": "not here"]
                return (try? JSONSerialization.data(withJSONObject: told)) ?? Data("{}".utf8)
            }.value
            FileHandle.standardOutput.write(answer + Data("\n".utf8))
        }
        exit(0)
    }
    RunLoop.main.run()
}

if let index = CommandLine.arguments.firstIndex(of: "--trace"), index + 2 < CommandLine.arguments.count {
    let side: CGFloat = 700
    if let art = ScreenDrawingController.artwork(CommandLine.arguments[index + 1], side: side), let lines = ScreenDrawingController.lines(of: art),
       let sheet = CGContext(data: nil, width: 1400, height: 700, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) {
        sheet.setFillColor(CGColor(gray: 1, alpha: 1))
        sheet.fill(CGRect(x: 0, y: 0, width: 1400, height: 700))
        var place = CGAffineTransform(scaleX: side, y: side)
        if let path = lines.copy(using: &place) {
            sheet.addPath(path)
            sheet.setLineWidth(3)
            sheet.strokePath()
        }
        sheet.draw(art, in: CGRect(x: side, y: 0, width: side, height: side))
        if let image = sheet.makeImage() {
            try? NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: CommandLine.arguments[index + 2]))
        }
    }
    exit(0)
}

if CommandLine.arguments.contains("--check-voice") {
    Task { @MainActor in
        await checkVoice()
        exit(0)
    }
    RunLoop.main.run()
}

if let index = CommandLine.arguments.firstIndex(of: "--render"), index + 1 < CommandLine.arguments.count {
    let folder = CommandLine.arguments[index + 1]
    exit(MainActor.assumeIsolated { render(folder: folder) })
}

let cliConfig = SlimeCLIConfig.parse(
    arguments: CommandLine.arguments,
    environment: ProcessInfo.processInfo.environment
)

if cliConfig.smokeTest {
    let code = MainActor.assumeIsolated {
        runSmokeTest(daemonURL: cliConfig.daemonURL)
    }
    exit(code)
}

MainActor.assumeIsolated {
    let app = NSApplication.shared
    let delegate = SlimePanelAppDelegate(daemonURLString: cliConfig.daemonURL)
    app.delegate = delegate
    withExtendedLifetime(delegate) {
        app.run()
    }
}
