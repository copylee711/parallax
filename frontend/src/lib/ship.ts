// 刘看山的飞船：一只扁碟，玻璃罩里坐着刘看山，底部一圈舷灯。只用黑白灰。巡星（voyage.ts）和结果星图（starScene.ts）共用。
import * as THREE from 'three'
import type { KanshanParts } from './kanshan'
import { buildKanshan } from './kanshan'

export function buildSaucer(): { group: THREE.Group; pilot: KanshanParts } {
  const ship = new THREE.Group()
  const hull = new THREE.Mesh(new THREE.SphereGeometry(1, 48, 16), new THREE.MeshStandardMaterial({ color: 0x2a2f36, roughness: 0.45, metalness: 0.6 }))
  hull.scale.set(1, 0.22, 1)
  ship.add(hull)
  const rim = new THREE.Mesh(new THREE.TorusGeometry(1, 0.05, 10, 64), new THREE.MeshStandardMaterial({ color: 0xd0d7de, roughness: 0.35, metalness: 0.4 }))
  rim.rotation.x = Math.PI / 2
  ship.add(rim)
  const lightMat = new THREE.MeshBasicMaterial({ color: 0xf0f6fc })
  for (let i = 0; i < 10; i++) {
    const a = (i / 10) * Math.PI * 2
    const light = new THREE.Mesh(new THREE.SphereGeometry(0.045, 8, 6), lightMat)
    light.position.set(Math.cos(a) * 0.82, -0.12, Math.sin(a) * 0.82)
    ship.add(light)
  }
  const dome = new THREE.Mesh(new THREE.SphereGeometry(0.62, 40, 20, 0, Math.PI * 2, 0, Math.PI / 2),
    new THREE.MeshPhysicalMaterial({ color: 0xffffff, roughness: 0.05, transmission: 0.9, thickness: 0.1, transparent: true, opacity: 0.35 }))
  dome.position.y = 0.12
  ship.add(dome)
  const pilot = buildKanshan()
  pilot.root.scale.setScalar(0.42)
  pilot.root.position.set(0, 0.36, 0)
  ship.add(pilot.root)
  return { group: ship, pilot }
}
