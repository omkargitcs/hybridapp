Vagrant.configure("2") do |config|
  config.vm.box = "generic/ubuntu2404"
  config.vm.hostname = "ubuntu-private"
  config.vm.network "public_network"

  config.vm.provider "virtualbox" do |v|
    v.memory = 4096
    v.cpus = 2
  end
  config.vm.provider "vmware_desktop" do |v|
    v.vmx["memsize"] = "4096"
    v.vmx["numvcpus"] = "2"
  end
  config.vm.provider "hyperv" do |h|
    h.memory = 4096
    h.cpus = 2
  end
  config.vm.provider "libvirt" do |l|
    l.memory = 4096
    l.cpus = 2
  end

  config.vm.provision "shell", path: "bootstrap.sh"
end
