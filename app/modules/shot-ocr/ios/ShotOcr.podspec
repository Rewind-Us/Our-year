Pod::Spec.new do |s|
  s.name = 'ShotOcr'
  s.version = '0.1.0'
  s.summary = 'Read text in screenshots with Apple Vision'
  s.homepage = 'https://github.com/Rewind-Us/Our-year'
  s.author = 'Rewind-Us'
  s.source = { :git => 'https://github.com/Rewind-Us/Our-year.git' }
  s.platform = :ios, '16.4'
  s.swift_version = '5.9'
  s.static_framework = true
  s.dependency 'ExpoModulesCore'
  s.frameworks = 'ImageIO', 'Photos', 'Vision'
  s.source_files = '**/*.swift'
end
